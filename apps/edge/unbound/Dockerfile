# Debian's own package, so the root hints and trust anchor come from dns-root-data and there is no third-party image to trust. Rebuilds pick up Debian security updates.
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends unbound dns-root-data bind9-dnsutils \
    && rm -rf /var/lib/apt/lists/*
# Debian's config points at a trust anchor that only exists once the helper has run, so seed it before checking. The local settings in homelab.conf are mounted at run time.
RUN /usr/libexec/unbound-helper root_trust_anchor_update && unbound-checkconf
# Same steps as Debian's systemd unit. On start the helper refreshes the anchor in the volume if dns-root-data is newer.
CMD ["sh", "-c", "/usr/libexec/unbound-helper root_trust_anchor_update && exec unbound -d -p"]
