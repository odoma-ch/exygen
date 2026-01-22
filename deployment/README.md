## Setting up the deployment on the OKD cluster:
- Deploy a Redis DB using the PSNC Helm Chart: https://docs.psnc.pl/pages/viewpage.action?spaceKey=PAAS&title=Redis#tab-HA 
    - First create a secret which will be used to authenticate with Redis: `oc create secret generic graphchat-redis-secret --from-literal=redis-password='' -n graphia-app1-staging`
    - Redis deployment options are in the: `redis.yaml` file.
    - `helm upgrade -i graphchat-redis oci://registry.paas.psnc.pl/helm/redis-simple -f redis.yaml`
    - Port forwarding the Redis DB for development purposes is recommended: `oc port-forward svc/graphchat-redis-redis-simple-master 6379:6379`
- Building, pushing the docker image for the worker:
    - `docker build --platform linux/amd64 -f Dockerfile_worker -t registry.paas.psnc.pl/graphia/graphchat-worker:v0.6 .`
    - `docker push registry.paas.psnc.pl/graphia/graphchat-worker:v0.6`
- Building, pushing the docker image for the API:
    - `docker build --platform linux/amd64 -f Dockerfile_api -t registry.paas.psnc.pl/graphia/exygen-api:v0.10 .`
    - `docker push registry.paas.psnc.pl/graphia/exygen-api:v0.10`


## For setting up the Route:
- Under Networking, go to Routes and click on Create Route.
- Add name of the service you want to attach to and also the port you want to select
- Set the security to be "Secure Route" and set the TLS termination to be "Edge" and Insecure traffic to be "Redirect"
- for the route to be public and accessible anywhere: haproxy.router.openshift.io/ip_whitelist: 0.0.0.0/0
