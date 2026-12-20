# OpenTofu for Incus

Ansible manages the host and ZFS pools. It initializes the Incus storage pool, default profile and `incusbr0` once. The configurations here only reference those existing objects. Import them into OpenTofu state before managing later changes there.

The [web UI](../docs/bootstrap.md) uses the HTTPS API on port 8443. OpenTofu uses the Unix socket over SSH instead.

## Immich

Deployed on 20 December 2026 for testing, without real photos and without a backup.

| Where | What it does |
| --- | --- |
| [`immich/volumes`](immich/volumes/main.tf) | Creates the volumes `immich-db` and `immich-thumbs` on `fast`, and `immich-library` on `bulk`. They refuse to be destroyed |
| [`immich`](immich/main.tf) | Creates the container `immich` at `10.10.20.10` and attaches the volumes under `/srv/immich`. Cloud-init adds the admin user and SSH, nothing else |
| [`apps/compute/immich`](../apps/compute/immich/compose.yaml) | The Compose stack. Ansible installs Docker and deploys it with the same roles as the edge |

### Application layout

Immich is the first stack to use this layout. The two OpenTofu configurations keep the data volumes separate from the container lifecycle.

```mermaid
flowchart TB
    host["1 · Ansible on Compute<br/>ZFS, Incus and networking"] --> volumes["2 · OpenTofu<br/>Create persistent volumes"]
    volumes --> instance["3 · OpenTofu<br/>Create container and attach volumes"]
    instance --> deploy["4 · Ansible in the container<br/>Install Docker and deploy Compose"]
    volumes -.-> data["Kept on replacement<br/>fast · Database and thumbnails<br/>bulk · Library"]
    instance -.-> root["Rebuilt on replacement<br/>fast · Root disk and ML cache"]
```

The volumes survive a container replacement. They share the host with the container, so losing the pools would still lose the data.

Run from the repository root on the admin workstation, with OpenTofu and the SSH alias `compute`. The prototype's [wrapper](prototype/connect) forwards the Incus socket and passes its arguments to `tofu`.

```sh
tofu -chdir=provision/immich/volumes init
tofu -chdir=provision/immich init
provision/prototype/connect -chdir=../immich/volumes apply
provision/prototype/connect -chdir=../immich apply
make deploy LIMIT=immich
```

Then open `http://10.10.20.10:2283` and create the admin account right away. The first visitor gets it.

After a change to the Compose file, such as a Renovate update, run `make deploy LIMIT=immich` again. To rebuild the container and keep the data, replace it and deploy. The machine learning models sit on the root disk and are downloaded again.

```sh
provision/prototype/connect -chdir=../immich apply -replace=incus_instance.immich
make deploy LIMIT=immich
```

### GPU

Immich uses the RTX 3060 for machine learning and for video transcoding. The card stays shared. Another container gets it with the same `gpu` device and `nvidia.*` settings as in [`main.tf`](immich/main.tf), and `docker_gpu: true` in its host vars.

- Incus mounts the NVIDIA libraries of the host into the container each time it starts (`nvidia.runtime`). Nothing from the driver is installed in the container.
- The [`docker_gpu`](../configure/roles/docker_gpu/tasks/main.yml) role installs the NVIDIA CDI tools. At each boot of the container they describe the mounted driver to Docker, before Docker starts. Nothing updates them by itself yet. Run `sudo apt update && sudo apt upgrade` in the container, which updates Docker too.
- The Compose stack uses the `-cuda` image and the official `hwaccel.ml.yml` and `hwaccel.transcoding.yml`. Replace both files with those of the new release before a major update.

To deploy it, apply, restart the container and run Ansible. The change is made in place and leaves the volumes alone. The restart is required because the libraries are only mounted at start.

```sh
provision/prototype/connect -chdir=../immich plan
provision/prototype/connect -chdir=../immich apply
ssh compute incus restart immich
make deploy LIMIT=immich
```

The plan must show one change in place and nothing to add or destroy. Immich was away twice for about 15 seconds in the test.

The Compose file selects NVENC with `IMMICH_CONFIG_FFMPEG_ACCEL`, so nothing has to be set in the admin page. Machine learning needs no setting. Check with `ssh compute nvidia-smi` during a job. It lists `python` for machine learning and `ffmpeg` for transcoding. The machine learning log says that TensorRT-RTX is unavailable, because that library needs a newer driver than 550. Immich then uses CUDA, which is fine.

To go back to the CPU, revert the GPU change in git, `IMMICH_CONFIG_FFMPEG_ACCEL` included. Stop the container before the apply, because Incus cannot take the card away from a running one. The apply starts it again.

```sh
ssh compute incus stop immich
provision/prototype/connect -chdir=../immich apply
make deploy LIMIT=immich
```

After a driver update, reboot compute before restarting the container. A running container should keep its old libraries, even across a restart of Docker. Restarting the container itself mounts the new ones, which do not match the kernel module until the reboot, and it may not start. If the GPU is missing after a boot, Immich does not start at all. `homelab-boot-check` reports that case.

### State and password

OpenTofu state is local, in `terraform.tfstate` next to each `main.tf`, and gitignored. It holds no secrets. Run OpenTofu from one permanent checkout, because a worktree takes its state with it when it is removed. If the volume state is lost, import the three volumes again. The container is not affected. If the instance state is lost, delete the container with Incus, then apply and deploy again. The volumes keep the data. The last argument of the import is project, pool and volume name.

```sh
provision/prototype/connect -chdir=../immich/volumes import 'incus_storage_volume.immich["immich-db"]' default/fast/immich-db
```

The database password is in `secrets/compute-immich.sops.env`. Postgres only reads it when it creates an empty database. Changing it later also needs an `ALTER USER` in Postgres.

## Disposable storage test

The [prototype](prototype/main.tf) creates the Incus project `lab-idmap`, an unprivileged Debian 13 container with a 6 GiB root disk and a separate 1 GiB custom volume on `fast`. It reuses the default profile and image cache. Docker runs inside the guest. The test publishes no ports and needs no GPU.

Run from the admin workstation with OpenTofu and an SSH alias named `compute` that can use the Incus admin socket. The [wrapper](prototype/connect) forwards that socket over SSH for one command. Keep the local state until cleanup succeeds. Use one checkout at a time and stop if the project already exists without matching state.

```sh
cd provision/prototype
tofu init
./connect apply
./probe write
./connect apply -replace=incus_instance.guest
./probe verify
./connect plan
```

Expect three new resources on the first apply and only the guest to be replaced on the second. The probe installs Docker and Compose in each fresh guest. It prints the guest ID maps and runs BusyBox as UID 12345 and GID 23456. The second run checks the original boot ID and file ownership before appending to the file. The final plan should be empty.

Run cleanup even if a probe fails. Review the destroy plan before confirming. This deletes the test data too.

```sh
./connect destroy
tofu state list
ssh compute incus project list
```

Expect empty state and no `lab-idmap` project. Incus may keep the cached Debian image. This tests Incus-managed ZFS volumes. See the [compute experiments](experiments.md) for separate tests of host datasets and GPU sharing.
