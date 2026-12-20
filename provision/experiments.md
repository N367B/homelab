# Compute experiments

On 13 December 2026 we tested two unprivileged Debian 13 system containers on Incus 7.0.2 with nested Docker. The [OpenTofu prototype](README.md) covers the managed-volume test. The additional tests below used the Incus CLI in a disposable project. No production guests or new profiles were installed.

## Shared files and recovery

We mounted a new 1 GiB quota dataset under `bulk` into both guests at `/share`. Only the writer had a writable Incus disk device. Docker mounted that directory once at `/data` in each guest. We left `bulk/media` untouched.

- Both guests mapped ID 0 to 1000000 for users and groups. We gave the empty dataset root mode 2770 and host ownership 1012345:1023456. Docker ran as 12345:23456. Check both ID maps before provisioning a share. These numbers belong to the test.
- The writer linked `downloads/proof` to `library/proof`. Both names had the same inode and link count 2 on the host. The reader could read the file and got a read-only filesystem error when trying to create another.
- We took a snapshot, deleted both names, cloned the snapshot read-only and destroyed the writer. A fresh guest running the same non-root identity read the original contents and verified that the two names still shared an inode. This checks local recovery only. Losing the pool would also lose the snapshot.

For workflows that need hardlinks, keep staging and library directories in one dataset and expose their common parent once to the process creating links. A player can receive just the library subtree read-only. Split unrelated data when retention, access or backup requirements differ. Never change ownership recursively on a populated dataset to accommodate a guest.

## Shared GPU

We attached the same RTX 3060 by PCI address as an Incus physical GPU device in both containers. The host kept its NVIDIA 550.163.01 driver. For this test we copied matching driver libraries into each temporary guest and mounted them read-only into Docker. Both non-root processes received only `nvidia0`, `nvidiactl` and `nvidia-uvm` from the guest. The test image used Debian FFmpeg and its runtime dependencies.

One process encoded synthetic 720p video with H.264 NVENC while the other scaled a second stream to 640×360 with CUDA. Both ran for ten seconds and exited successfully. The host reported both FFmpeg processes concurrently. This proves concurrent access on this driver. It does not establish sustained capacity, VRAM isolation, model inference performance or support for any specific application.

On 20 December 2026 we repeated this with the Immich v4.0.0 images and `nvidia.runtime`, which replaces the copied libraries with mounts from the host. Immich encoded and decoded video on the card, and its image model took 7 ms per picture on CUDA instead of 115 ms on eight CPU threads. See [GPU](README.md#gpu) for the setup. A real driver upgrade is still untested, so check the GPU after the first one. Keep GPU access opt-in. Workloads sharing this card compete for memory and compute time.

## Reachability and cleanup

A disposable HTTP endpoint published by Docker on the reader's Incus address returned the expected body from both edge and the admin PC via the existing LAN routing. This did not test Caddy, WireGuard or access from the internet. A client on the LAN can bypass the reverse proxy, which is accepted (see [routing.md](../docs/routing.md#backend-port-policy)).

We removed the endpoint, guests, project, clone, snapshot and scratch dataset. Incus had no instances left and both pools reported healthy.

## What to keep flexible

Start with one workload and add another only when needed. Let Ansible manage host datasets. Keep long-lived data outside the lifecycle of disposable guests. OpenTofu can manage guest limits and device attachments independently of the Compose services inside. Use separate guests when trust, lifecycle or resource requirements differ. A VM remains an option for workloads needing their own kernel.

Before choosing permanent profiles, document each workload's persistent paths, writer identities, access policy, recovery target and optional hardware. Leave application names, IP assignments and resource budgets open until a real workload needs them.
