# Do not let the server rewrite the client address from X-Forwarded-For.
# TRUST_PROXY_HOPS (app/shared/rate_limit.py) is the only control.
forwarded_allow_ips = ""
