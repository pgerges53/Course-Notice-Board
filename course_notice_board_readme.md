# Course Notice Board (CET 322)

A web application built with **Flask** and **PostgreSQL** for managing and viewing academic announcements. Instructors sign in to post or delete announcements, while students browse announcements ordered from newest to oldest.

The same application is deployed and compared across four architectures:
1. **Stage 1 — Virtual Machine:** Gunicorn + Nginx + PostgreSQL on RHEL 10 (VMware).
2. **Stage 2 — Containers:** Application and PostgreSQL containers on a shared network with a named volume.
3. **Stage 3 — Kubernetes:** Deployment and Service on Minikube with self-healing and scaling.
4. **Stage 4 — Hybrid:** PostgreSQL running on the VM while the containerized web app runs on Minikube and connects to the VM IP.

---

## Configuration (Environment Variables)

The application reads configuration values from environment variables:

| Variable | Purpose | Example Value |
| :--- | :--- | :--- |
| `DB_HOST` | PostgreSQL host address, service name, or VM IP | `127.0.0.1` / `192.168.192.132` |
| `DB_PORT` | PostgreSQL port | `5432` |
| `DB_USER` | Database username | `nbuser` |
| `DB_PASSWORD` | Database password | `CHANGE_ME` |
| `DB_NAME` | Database name | `noticeboard` |
| `SECRET_KEY` | Flask session secret key | `CHANGE_ME` |

- **Health check endpoint:** `GET /health` (returns `ok`).
- **Security note:** Replace every `CHANGE_ME` placeholder before running. No real passwords, keys, or personal/student data are stored in this repository.

---

## Repository Structure

- `app.py`, `seed.py`, `schema.sql`, `requirements.txt` — Flask web app, database schema and seed script, and Python dependencies.
- `templates/` — HTML templates for viewing and managing announcements.
- `Dockerfile` — Container image build definition for the Flask application.
- `k8s/` — Kubernetes manifests (`db.yaml`, `web.yaml`).
- `vm/INSTALL.md` — Detailed step-by-step deployment guide across all four stages.

---

## Four Deployment Stages Explained

### Stage 1: Virtual Machine (RHEL 10 on VMware)
- **What runs here:** PostgreSQL and Gunicorn (`127.0.0.1:8000`) run on the Linux VM, exposed on port `80` through **Nginx** as a reverse proxy.
- **Key setup steps:**
  1. Install Python 3, `nginx`, and `postgresql-server`, initialize PostgreSQL, create database `noticeboard` and user `nbuser`, and configure `scram-sha-256` authentication.
  2. Create a Python virtual environment, install dependencies, set environment variables, and run `python seed.py`.
  3. Run Gunicorn via a `systemd` service (`noticeboard.service`) on `127.0.0.1:8000`.
  4. Configure Nginx reverse proxy on port `80`, open HTTP in `firewalld`, enable `httpd_can_network_connect` on SELinux, and verify `/health` and `http://<VM_IP>` from the host browser.

### Stage 2: Containers (Network + Named Volume)
- **What runs here:** The web application (`noticeboard:1.0`) and PostgreSQL run as two separate containers attached to a shared network (`nbnet`), with PostgreSQL data stored in a named volume (`pgdata`).
- **Key setup steps:**
  1. Build the application image: `docker build -t noticeboard:1.0 .`
  2. Create the network and volume: `docker network create nbnet` and `docker volume create pgdata`.
  3. Run the `db` container with volume `pgdata` mounted at `/var/lib/postgresql/data` and the `web` container connected to `nbnet` (`-p 8080:8000`, `DB_HOST=db`).
  4. Seed the database (`docker exec web python seed.py`), verify `/health`, and confirm that recreating the `db` container on `pgdata` preserves stored announcements.

### Stage 3: Kubernetes (Minikube)
- **What runs here:** The application runs as a **Deployment** (two replicas) exposed via a **Service** on a local **Minikube** cluster.
- **Key setup steps:**
  1. Start Minikube (`minikube start`) and load `noticeboard:1.0` into the cluster image store if needed.
  2. Apply `k8s/db.yaml` and `k8s/web.yaml` (`kubectl apply -f k8s/db.yaml -f k8s/web.yaml`). Ensure `enableServiceLinks: false` is set on the `web` Pod spec so Kubernetes does not overwrite `DB_PORT` with a `tcp://...` service link variable.
  3. Seed the database (`kubectl exec deploy/web -- python seed.py`) and verify `/health` through the exposed service.
  4. Demonstrate **self-healing** (delete one `web` Pod and observe automatic replacement) and **scaling** (`kubectl scale deployment web --replicas=4`).

### Stage 4: Hybrid Architecture (Minikube App + VM Database)
- **What runs here:** PostgreSQL stays on the VM (`<VM_IP>`) for persistent storage outside the Pod lifecycle, while the containerized `web` Deployment runs on Minikube and connects to the VM over the network.
- **Key setup steps:**
  1. Configure PostgreSQL on the VM (`listen_addresses = '*'`, allow the Minikube subnet in `pg_hba.conf`, restart PostgreSQL, and open port `5432` in `firewalld`).
  2. Set `DB_HOST` in `k8s/web.yaml` to the VM IP address (e.g., `192.168.192.132`), apply `k8s/web.yaml`, and remove the temporary in-cluster `db` resources.
  3. Add an announcement through the application, verify it is stored in the VM's PostgreSQL database, delete all `web` Pods, and confirm the announcement remains intact after Pods are recreated.