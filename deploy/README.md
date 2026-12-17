# One site for all projects

A home page that lists every project, and one page per project. The same image
runs in two ways:

- **On SciLifeLab Serve**, as one public or link-only app. Serve gives it HTTPS.
  Serve does not allow sensitive data: only data you could publish with the paper.
- **On your own server** (a UU virtual server, a lab machine), behind a sign-in.

While no projects are mounted, the site shows two example projects with made-up
data (`example-projects/`).

## On SciLifeLab Serve

The image follows Serve's rules: it runs as user 1000, listens on port 8501, starts
with `start-script.sh` in its working folder, and has a health check.

1. Build the image for Serve's machines and push it to a public registry, with a
   new tag for every version (never `latest`):

   ```bash
   docker build --platform linux/amd64 -t <user>/vizlish-site:0.1.0 .
   docker push <user>/vizlish-site:0.1.0
   ```

2. In Serve, create a custom app with that image, port 8501, and the project's
   storage mounted at `/home/vizlish/projects`.
3. Upload each project folder (its `study.yaml` and data) to that storage with
   Serve's file manager. Reload the site and the project is there.

To test it the way Serve runs it, on your own computer:

```bash
docker build -t vizlish-site .
docker run --rm -p 8501:8501 --user 1000 -v "$PWD/example-projects:/home/vizlish/projects:ro" vizlish-site
```

and open <http://localhost:8501>.

## On your own server, with a sign-in

```
browser ──HTTPS──> Caddy ──> oauth2-proxy (sign-in) ──> Vizlish ──reads──> projects/ (read-only)
```

Only Caddy is reachable from outside. Every request, pages and scan files alike,
passes the sign-in first.

### Set up the server (once)

Needs Docker with Compose, a domain name pointing at the server, and ports 80 and
443 open.

1. Copy this `deploy` folder to the server and go into it.
2. Make the settings file and fill it in:

   ```bash
   cp .env.example .env
   openssl rand -base64 32 | tr -- '+/' '-_'    # paste the output as COOKIE_SECRET
   ```

3. Add the first user (see below).
4. Start everything:

   ```bash
   docker compose up -d --build
   ```

5. Check that nothing opens without signing in. Every line must say `ok`:

   ```bash
   ./check_signin.sh https://your-site-address
   ```

On older Docker installs the command is `docker-compose` instead of `docker compose`.

### Users

People sign in with their email and a password. There is no sign-up page; an admin
adds each person. Passwords are stored as bcrypt hashes in `auth/users.htpasswd`.

```bash
htpasswd -B auth/users.htpasswd name@uu.se     # add a user or change a password (asks for it)
htpasswd -D auth/users.htpasswd name@uu.se     # remove a user
```

The first time, add `-c` to create the file: `mkdir -p auth && htpasswd -Bc auth/users.htpasswd name@uu.se`.
Then run `docker compose restart oauth2-proxy`; people already signed in stay signed
in. If `htpasswd` is missing, install
`apache2-utils` (Debian/Ubuntu) or `httpd-tools` (Red Hat).

A sign-in lasts 12 hours. To sign out, open `/oauth2/sign_out`.

### Add a project

Put a folder in `projects/` with the project's `study.yaml` and its data files:

```
projects/
  organ-gwas/
    study.yaml
    Volumes/...
    Organwise_Data/...
```

Reload the home page and the project is there, at `/organ-gwas`. Remove the folder
to take it down. Nothing needs a restart. If the `study.yaml` has a mistake, the
home page marks that project and its page shows what to fix; the others stay up.

The paths in a `study.yaml` must stay inside its own folder.

### Where the data lives

`PROJECTS_DIR` in `.env` is the folder the site reads, mounted read-only. It can be
a folder on the server's own disk, or university or SciLifeLab storage mounted on
the server (NFS, SMB, or object storage through `rclone mount`). Large scans load
faster from the server's own disk.

### Update Vizlish

Rebuild the image. It installs the release named in the `Dockerfile`; to use
another release, pass its wheel address, or copy a wheel into `wheels/` and pass
`wheels/<file>.whl`:

```bash
docker compose build --build-arg VIZLISH_WHEEL=<wheel address> vizlish
docker compose up -d
```

### Switch to university sign-in

When UU IT has registered the site in Entra ID, replace the `htpasswd_file`,
`display_htpasswd_form`, `provider`, `client_id` and `client_secret` lines in
`oauth2-proxy.cfg` with UU's details (`provider = "oidc"`, plus the
`oidc_issuer_url`, `client_id` and `client_secret` UU IT gives you), set
`email_domains` to the domains allowed in, and run `docker compose up -d`. Nothing
else changes.

### Logs

```bash
docker compose logs -f              # everything
docker compose logs -f oauth2-proxy # who signed in, and failed sign-ins
```
