# OpenTofu for Incus

Ansible manages the host and ZFS pools. It initializes the Incus storage pool, default profile and `incusbr0` once. The prototype only references those existing objects. Import them into OpenTofu state before managing later changes there. Production workloads and their state backend are still planned.

The [web UI](../docs/bootstrap.md) uses the HTTPS API on port 8443. The prototype uses the Unix socket over SSH instead.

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
