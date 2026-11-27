# Course Notice Board (CET 322) — Complete 4-Stage Deployment Guide

This document provides a reproducible reference for deploying and verifying the **Course Notice Board** web application across all four deployment models required in **CET 322**:

1. **Stage 1:** Virtual Machine (`systemd` + Gunicorn + Nginx + PostgreSQL)
2. **Stage 2:** Containers (Container Image + Network + Persistent Volume)
3. **Stage 3:** Kubernetes (Minikube + Deployment + NodePort Service + Self-Healing + Scaling)
4. **Stage 4:** Hybrid Architecture (Application Pods on Minikube connected to PostgreSQL on the VM)

> **Security Note:** Replace `CHANGE_ME` placeholders with your local environment password. Never commit real credentials or secrets to the Git repository.

---

## Stage 1: Virtual Machine Deployment (VM + Nginx + PostgreSQL)

### 1. System Registration & Base Packages
1. If using RHEL, register the system and confirm repositories are available:
   ```bash
   sudo subscription-manager register --username <YOUR_RH_USERNAME>
   sudo subscription-manager status
   sudo dnf repolist
   ```
2. Update packages and install required tools:
   ```bash
   sudo dnf update -y
   sudo dnf install -y git python3 python3-pip python3-devel gcc curl wget vim
   ```

### 2. PostgreSQL Setup
1. Install, initialize, and start PostgreSQL:
   ```bash
   sudo dnf install -y postgresql-server postgresql-contrib
   sudo postgresql-setup --initdb
   sudo systemctl enable --now postgresql
   ```
2. Create the database, user, and ownership:
   ```bash
   sudo -u postgres psql -c "CREATE DATABASE noticeboard;"
   sudo -u postgres psql -c "CREATE USER nbuser WITH PASSWORD 'CHANGE_ME';"
   sudo -u postgres psql -c "ALTER DATABASE noticeboard OWNER TO nbuser;"
   ```
3. Enable `scram-sha-256` password authentication for local connections in `/var/lib/pgsql/data/pg_hba.conf` and restart PostgreSQL:
   ```bash
   sudo sed -i -E 's#^(host\s+all\s+all\s+(127\.0\.0\.1/32|::1/128)\s+)ident#\1scram-sha-256#' /var/lib/pgsql/data/pg_hba.conf
   sudo systemctl restart postgresql
   PGPASSWORD=CHANGE_ME psql -h 127.0.0.1 -U nbuser -d noticeboard -c "SELECT 1;"
   ```

### 3. Application Service (`systemd` + Gunicorn)
1. Prepare the virtual environment and install dependencies:
   ```bash
   cd /root/noticeboard
   python3 -m venv venv
   source venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
2. Seed the database:
   ```bash
   export DB_HOST=127.0.0.1
   export DB_PORT=5432
   export DB_NAME=noticeboard
   export DB_USER=nbuser
   export DB_PASSWORD=CHANGE_ME
   python seed.py
   ```
3. Create `/etc/systemd/system/noticeboard.service` to run Gunicorn on `127.0.0.1:8000`:
   ```ini
   [Unit]
   Description=Course Notice Board Gunicorn Service
   After=network.target postgresql.service

   [Service]
   User=root
   WorkingDirectory=/root/noticeboard
   Environment="DB_HOST=127.0.0.1"
   Environment="DB_PORT=5432"
   Environment="DB_NAME=noticeboard"
   Environment="DB_USER=nbuser"
   Environment="DB_PASSWORD=CHANGE_ME"
   ExecStart=/root/noticeboard/venv/bin/gunicorn --bind 127.0.0.1:8000 --workers 2 app:app
   Restart=always
   RestartSec=3

   [Install]
   WantedBy=multi-user.target
   ```
4. Enable and start the service:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now noticeboard
   ```

### 4. Nginx Reverse Proxy & Verification
1. Install Nginx and configure reverse proxy on port `80` forwarding to `http://127.0.0.1:8000`:
   ```bash
   sudo dnf install -y nginx
   sudo systemctl enable --now nginx
   ```
   ```nginx
   server {
       listen 80;
       server_name _;

       location / {
           proxy_pass http://127.0.0.1:8000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }
   ```
2. Open HTTP in `firewalld`, set the SELinux boolean for reverse proxy connections, and reload Nginx:
   ```bash
   sudo firewall-cmd --permanent --add-service=http
   sudo firewall-cmd --reload
   sudo setsebool -P httpd_can_network_connect 1
   sudo nginx -t && sudo systemctl restart nginx
   ```
3. Verify locally and from the host browser (`http://<VM_IP>`):
   ```bash
   curl -i http://127.0.0.1/health
   systemctl is-active noticeboard nginx postgresql
   ```

---

## Stage 2: Containers (Network + Persistent Volume)

### 1. Build Image & Create Network/Volume
1. Ensure container CLI compatibility (`podman-docker` or Docker Engine) and build the application image:
   ```bash
   cd /root/noticeboard
   docker build -t noticeboard:1.0 .
   ```
2. Create a bridge network and a persistent volume for PostgreSQL:
   ```bash
   docker network create nbnet
   docker volume create pgdata
   ```

### 2. Run Database & Web Containers
1. Start the PostgreSQL container attached to `nbnet` and `pgdata`:
   ```bash
   docker run -d --name db --network nbnet \
     -e POSTGRES_DB=noticeboard \
     -e POSTGRES_USER=nbuser \
     -e POSTGRES_PASSWORD=CHANGE_ME \
     -v pgdata:/var/lib/postgresql/data \
     docker.io/library/postgres:16
   ```
2. Start the web container connected to `nbnet` and exposed on port `8080`:
   ```bash
   docker run -d --name web --network nbnet -p 8080:8000 \
     -e DB_HOST=db \
     -e DB_USER=nbuser \
     -e DB_PASSWORD=CHANGE_ME \
     -e DB_NAME=noticeboard \
     noticeboard:1.0
   ```
3. Initialize tables/seed data and verify `/health`:
   ```bash
   docker exec web python seed.py
   curl -i http://127.0.0.1:8080/health
   ```

### 3. Volume Persistence Test
1. Insert a test announcement (via the web UI or `psql`), then recreate the `db` container using the same `pgdata` volume:
   ```bash
   docker rm -f db
   docker run -d --name db --network nbnet \
     -e POSTGRES_DB=noticeboard \
     -e POSTGRES_USER=nbuser \
     -e POSTGRES_PASSWORD=CHANGE_ME \
     -v pgdata:/var/lib/postgresql/data \
     docker.io/library/postgres:16
   sleep 3
   docker exec db psql -U nbuser -d noticeboard -c "SELECT id, title FROM announcements;"
   ```

---

## Stage 3: Kubernetes (Minikube)

### 1. Start Cluster & Load Image
1. Start Minikube and verify node readiness:
   ```bash
   minikube start --driver=podman --container-runtime=cri-o --force
   kubectl get nodes
   ```
2. Load the built image into Minikube:
   ```bash
   docker save localhost/noticeboard:1.0 -o /tmp/nb.tar
   minikube image load /tmp/nb.tar
   minikube image ls | grep noticeboard
   ```

### 2. Deploy Manifests & Seed
1. Apply the Kubernetes manifests stored in `k8s/` (`db.yaml` and `web.yaml`, with `enableServiceLinks: false` on the `web` Pod spec so Kubernetes does not overwrite `DB_PORT` with a `tcp://...` service link variable):
   ```bash
   cd /root/noticeboard/k8s
   kubectl apply -f db.yaml -f web.yaml
   kubectl get pods -w
   ```
2. Run the seed script and check the exposed NodePort service URL:
   ```bash
   kubectl exec deploy/web -- python seed.py
   minikube service web --url
   curl http://192.168.49.2:30080/health
   ```

### 3. Self-Healing & Scaling Tests
1. **Self-healing** (delete one `web` Pod and confirm a replacement Pod is created while service stays reachable):
   ```bash
   kubectl get pods -l app=web
   kubectl delete $(kubectl get pods -l app=web -o name | head -1)
   kubectl get pods -l app=web
   curl http://192.168.49.2:30080/health
   ```
2. **Scaling** (scale `web` replicas from `2` to `4` and back to `2`):
   ```bash
   kubectl scale deployment web --replicas=4
   kubectl get pods -l app=web
   kubectl scale deployment web --replicas=2
   ```

---

## Stage 4: Hybrid Architecture (Pods on Minikube + Database on VM)

### 1. Allow Remote Database Access on the VM
1. Configure PostgreSQL on the VM (`<VM_IP>`, e.g., `192.168.192.132`) to listen on all interfaces, allow the Minikube subnet (`192.168.49.0/24`), restart PostgreSQL, and open port `5432` in `firewalld`:
   ```bash
   sudo sed -i "s/^#\?listen_addresses.*/listen_addresses = '*'/" /var/lib/pgsql/data/postgresql.conf
   echo "host all all 192.168.49.0/24 scram-sha-256" | sudo tee -a /var/lib/pgsql/data/pg_hba.conf
   sudo systemctl restart postgresql
   sudo firewall-cmd --permanent --add-port=5432/tcp
   sudo firewall-cmd --reload
   ```
2. Test connectivity from a temporary Pod inside the cluster:
   ```bash
   kubectl run pgtest --rm -it --image=docker.io/library/postgres:16 --restart=Never -- \
     psql "postgresql://nbuser:CHANGE_ME@192.168.192.132:5432/noticeboard" -c "SELECT 1;"
   ```

### 2. Point `web` Deployment to the VM Database & Verify Persistence
1. Update `DB_HOST` in `k8s/web.yaml` to the VM IP address (`192.168.192.132`), apply `web.yaml`, and remove the in-cluster `db` deployment/service:
   ```bash
   cd /root/noticeboard/k8s
   sed -i 's/{name: DB_HOST, value: db}/{name: DB_HOST, value: "192.168.192.132"}/' web.yaml
   kubectl apply -f web.yaml
   kubectl rollout status deployment web
   kubectl delete -f db.yaml
   ```
2. Verify that adding an announcement via the Kubernetes service stores it in the VM's PostgreSQL database and survives deleting all `web` Pods:
   ```bash
   sudo -u postgres psql -d noticeboard -c "SELECT id, title FROM announcements;"
   kubectl delete pod -l app=web
   kubectl wait --for=condition=ready pod -l app=web --timeout=60s
   curl -s http://192.168.49.2:30080/ | grep -i "<h5"
   ```