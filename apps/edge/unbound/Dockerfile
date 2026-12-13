# Debian's own package, so the root hints and trust anchor come from dns-root-data and there is no third-party image to trust. Renovate bumps the digest, and the rebuild that follows pulls current Debian packages.
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
RUN apt-get update \
    && apt-get install -y --no-install-recommends unbound dns-root-data bind9-dnsutils \
    && rm -rf /var/lib/apt/lists/*
# Debian's config points at a trust anchor that only exists once the helper has run, so seed it before checking. The local settings in homelab.conf are mounted at run time.
RUN /usr/libexec/unbound-helper root_trust_anchor_update && unbound-checkconf
# Same steps as Debian's systemd unit. On start the helper refreshes the anchor in the volume if dns-root-data is newer. The chown covers a rebuild that gives the unbound user a different UID than the volume has.
CMD ["sh", "-c", "chown -R unbound:unbound /var/lib/unbound && /usr/libexec/unbound-helper root_trust_anchor_update && exec unbound -d -p"]
