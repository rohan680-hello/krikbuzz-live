# Competition deployment guide

Target service window through **31 January 2027**, inclusive. Keep the VM and DNS active through at least 1 February in the competition time zone. These instructions run the service on a server independent of the developer laptop. No cloud resources are created by cloning this repository.

## 1. Choose the host and check costs

**No-card route for eligible students.** Start at [Azure for Students](https://azure.microsoft.com/en-us/free/students/) and choose the student offer with $100 of credits. Read the [eligibility and spending rules](https://azure.microsoft.com/en-us/pricing/offers/ms-azr-0170p/). You must qualify as a full-time student aged 18 or older. Sign in or create a Microsoft account and verify your academic email. Use the full student offer, not the regular Azure free trial or Pay-As-You-Go. Stop if asked for a card, payment, upgrade or removal of a spending limit.

Check **Subscriptions** and **Cost Management + Billing** in the [Azure portal](https://portal.azure.com/). Verify the subscription type, expiry, unused student credits and free service entitlements. Microsoft lists 750 monthly hours for specified VM sizes for eligible new customers. One continuously running VM uses 744 hours in January. Account for any prior usage, disk, public IPv4, egress and all other resources. Credit exhaustion disables the subscription. Only continue if the whole period is covered with a safety margin. Never enable paid add-ons.

**Alternative.** AWS may request a payment method to verify identity. Stop if that happens. For an eligible new account, the [AWS Free Plan](https://aws.amazon.com/free/free-tier-faqs/) can cover a short demonstration. The plan expires after six months or exhaustion of credits, whichever comes first. Verify the Free Plan indicator, balance, end date and regional estimate for the entire period **before launching**. Include VM hours, storage, IPv4, outbound traffic and any backups. Stop if the console requests an upgrade, paid subscription or billable option. No free plan guarantees uninterrupted availability.

Alternatively, an [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) Ubuntu VM may work if capacity is available. Idle VM reclamation is a competition risk. A [Render free web service](https://render.com/docs/free) sleeps and lacks a persistent disk. Avoid it for this SQLite deployment.

## 2. Provision one Linux VM

### Azure for Students

1. In the portal choose **Virtual machines > Create > Azure virtual machine**. Select the verified student subscription, create a resource group such as krikbuzz-demo, then choose a region offering a free eligible size. Select Ubuntu Server 24.04 LTS x64, not a paid marketplace or Pro image. Try Standard_B2ats_v2 if covered by your account. Skip Spot, automatic shutdown, paid monitoring, backup plans, premium storage and additional services.
2. Choose an SSH key pair for azureuser. Store the private key locally outside the repository. Accept only a disk and IP configuration covered by the free allowances and student balance. Keep the OS disk persistent. In the network security group restrict SSH to your IP and allow public TCP 80 and 443. Do not expose Redis, the database or backend ports.
3. Review the regional estimate and remaining credits. Stop if a paid subscription, payment method or out-of-pocket spending is required. If covered, select **Create**. Open the VM's public IP resource, choose **Configuration**, enter a unique [DNS name label](https://learn.microsoft.com/en-us/azure/virtual-network/ip-services/public-ip-addresses), save and copy the exact fully qualified hostname. No separate domain purchase is required.
4. From your own terminal connect with the actual key path and hostname. Verify the server identity before accepting a new host key.

~~~sh
ssh -i ~/Downloads/krikbuzz.pem azureuser@YOUR_VM_HOSTNAME
~~~

Continue to **Install the application** below. The [Azure Linux VM guide](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/quick-create-portal) explains key download and SSH.

### AWS Free Plan alternative

1. In the EC2 console, check the account plan and choose **Launch instance**. Select an eligible Ubuntu 24.04 LTS image and an eligible shape such as t3.small only if the estimate is covered. Use one VM, a persistent encrypted boot volume with adequate headroom (20 GiB suggested) and a public address. Avoid spot instances and automatic shutdown schedules.
2. Set up key-based SSH. Allow inbound TCP 22 only from your administrator IP. Allow TCP 80 and 443 publicly. Keep 6379, 8000 and 8080 private. Permit outbound DNS, HTTPS and the push services. Review the cost summary before launch.
3. Point a hostname you control at the public address using a DNS A record. A free subdomain can work. Avoid a stale AAAA record. Confirm the hostname resolves before starting Caddy. If the public IP changes after a stop/start, update DNS. Do not purchase an address, domain or DNS service without checking costs.
4. Connect to the VM as ubuntu.

### Install the application

Install [Docker Engine with the Compose plugin](https://docs.docker.com/engine/install/ubuntu/) and Git. Verify the server clock is synchronized.

~~~sh
sudo systemctl enable --now docker
sudo docker compose version
git clone https://github.com/rohan680-hello/krikbuzz-live.git
cd krikbuzz-live
test -f compose.public.yaml
~~~

Do not transfer a laptop database or environment file.

## 3. Set secrets on the server

The competition host uses Groq. Use the free plan and check the available quota. For a fresh installation follow the Groq steps below. The following Bash commands create a private environment file for a fresh checkout. They refuse to overwrite an existing file. Never paste keys into chat, source, shell commands, CI logs or screenshots.

~~~bash
(
  set -eu
  set -C
  umask 077
  read -rp 'Public hostname, no https:// or path: ' domain
  read -rp 'Operator email for Web Push: ' contact
  read -rsp 'Groq API key: ' key
  printf '\n'
  test -n "$key" && test -n "$domain" && test -n "$contact" || exit 1
  printf 'SITE_DOMAIN=%s\nVAPID_SUBJECT=mailto:%s\nAI_KEY=use-groq-overlay\n' "$domain" "$contact" > .env
  printf 'GROQ_API_KEY=%s\n' "$key" > .env.groq
)
chmod 600 .env .env.groq
git check-ignore .env .env.groq
~~~

Docker Compose injects the key into the primary. Users with administrator or Docker access can inspect the environment. Restrict server access accordingly. Avoid printing rendered Compose configuration. The non-secret AI_KEY placeholder satisfies Compose interpolation. Always include the Groq override below so the real key and Groq endpoint are selected together. The Groq budgets are eight attempts per minute and 85 per rolling day. These limits can pause chat moderation during heavy traffic.

## 4. Launch and verify

~~~bash
dc() { sudo docker compose --env-file .env --env-file .env.groq -f compose.yaml -f compose.public.yaml -f compose.groq.yaml "$@"; }
dc config --quiet
dc up -d --build --wait --wait-timeout 180
dc ps
dc logs --tail 40 gateway
~~~

Caddy uses the configured hostname for [automatic HTTPS](https://caddyserver.com/docs/automatic-https). DNS and both public ports must work. The gateway, Redis and both application processes restart unless manually stopped. The match and certificate volumes persist across container recreation. Do not remove the named volumes.

From a separate machine with synchronized time and the Python dependencies installed, replace the example origin and run the following against your own server.

~~~sh
curl --fail https://your-host.example/api/health
python verify_live.py https://your-host.example --require-ai
~~~

The script creates a random fan, submits one prediction and one visible supportive chat message, and checks every required route. It verifies fan denial on the admin route. Authorized simulation is exercised by the isolated contract suite to avoid advancing the public match. It compares missed balls with HTTP history and measures five new deliveries across 50 simultaneous sockets. Wait for the first Groq caption batch before testing. Check the output for errors, timeouts or a maximum of 1,000 ms or more.

Open the same HTTPS URL in an incognito window. Confirm there is no provider login or certificate warning, the score advances, WSS connects and the test fan workflow in the README works. Disconnect for ten seconds, reconnect and verify ordered replay. Check a second network. Test push in a normal browser profile because private profiles can restrict notifications.

## 5. Keep the match running

- Sign out of SSH and verify the URL again. Check the health route, advancing sequence, container status, available disk and remaining credits daily. Use the same Compose files for every restart. Recreate the dc shell function after each login.
- At 2.5 seconds per delivery the database grows by roughly 34,560 rows per day. Watch disk and logs. Do not request full history repeatedly. Keep encrypted private backups off the VM using SQLite's online backup API. Verify restoration before relying on them.
- If a container fails, inspect its logs privately, check disk and restart only the affected service. Recheck ordering and latency. A stopped VM, provider suspension, DNS expiration, exhausted credits or disk loss can interrupt service. A single VM has no failover.
- Record the public URL, release commit and actual test results in the submission. Continue monitoring through the end of judging. Review retention and hosting costs after the competition before removing anything.
