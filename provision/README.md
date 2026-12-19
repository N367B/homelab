# OpenTofu for Incus

Ansible manages the host and ZFS pools. It initializes the Incus storage pool, default profile and `incusbr0` once. The configurations here only reference those existing objects. Import them into OpenTofu state before managing later changes there.

The [web UI](../docs/bootstrap.md) uses the HTTPS API on port 8443. OpenTofu uses the Unix socket over SSH instead.

## Immich

Tested in a disposable project with generated images on 19 December 2026. Not deployed yet.

| Where | What it does |
| --- | --- |
| [`immich/volumes`](immich/volumes/main.tf) | Creates the volumes `immich-db` and `immich-thumbs` on `fast`, and `immich-library` on `bulk`. They refuse to be destroyed |
| [`immich`](immich/main.tf) | Creates the container `immich` at `10.10.20.10` and attaches the volumes under `/srv/immich`. Cloud-init adds the admin user and SSH, nothing else |
| [`apps/compute/immich`](../apps/compute/immich/compose.yaml) | The Compose stack. Ansible installs Docker and deploys it with the same roles as the edge |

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
