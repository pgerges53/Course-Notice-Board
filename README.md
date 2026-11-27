# Course Notice Board (CET 322)
Flask + PostgreSQL deployed as VM, containers, Kubernetes, and hybrid.
Config via env vars: DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, SECRET_KEY.
Health check: GET /health

Stage 1 (VM): Nginx + gunicorn + PostgreSQL on RHEL 10 (VMware)
Stage 2: docker build -t noticeboard:1.0 . then run db + web on one network with a named volume
Stage 3: minikube start; kubectl apply -f k8s/web.yaml -f k8s/db.yaml; kubectl scale deployment web --replicas=4
Stage 4: database on the VM, set DB_HOST in k8s/web.yaml to the VM IP

Replace every CHANGE_ME before running. No real secrets are stored in this repo.
