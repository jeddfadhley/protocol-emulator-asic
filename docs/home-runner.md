# Setting up a home PC as a PEMU build machine

For a Windows 11 PC (Ryzen 7, 32 GB RAM, RTX 2070 Super, 200 GB free) that is
usually on. About an hour, mostly downloads. The PC joins as a **GitHub Actions
runner on a private repository** (`pemu-builds`), never on the public PEMU
repository: GitHub warns that a runner on a public repository lets anyone who
opens a pull request run code on your machine. The private repository's jobs
download the public PEMU code and run layouts, simulations and neural-net
training inside Docker.

## 1. Windows

1. Run Windows Update and restart.
2. Install the latest **NVIDIA driver** (GeForce Game Ready or Studio) from
   nvidia.com. It includes GPU support for WSL; do not install a separate
   Linux NVIDIA driver inside WSL.
3. Power: *Settings → System → Power* → when plugged in, **Sleep: Never**.
   *Settings → Windows Update → Advanced → Active hours*: set them to the
   hours the PC works overnight, so updates do not restart it mid-job.

## 2. Linux inside Windows (WSL2)

Open **PowerShell as Administrator**:

```powershell
wsl --install -d Ubuntu-24.04
```

Restart when asked, then open **Ubuntu** from the Start menu and choose a
Linux user name and password (this password stays on the PC; nobody else
needs it).

Give WSL most of the machine and keep it running: create the file
`C:\Users\<you>\.wslconfig` (Notepad, "All files", no .txt) containing:

```ini
[wsl2]
memory=26GB
processors=16
swap=8GB
vmIdleTimeout=-1
```

In Ubuntu, turn on systemd so services start by themselves:

```bash
echo -e "[boot]\nsystemd=true" | sudo tee /etc/wsl.conf
```

Then in PowerShell: `wsl --shutdown`, and open Ubuntu again.

## 3. Docker and the GPU (inside Ubuntu)

```bash
sudo apt update && sudo apt install -y docker.io git curl
sudo usermod -aG docker $USER      # then close and reopen Ubuntu
docker run --rm hello-world         # should print "Hello from Docker!"
nvidia-smi                          # should show the RTX 2070 SUPER
```

GPU inside Docker (for neural-net training), NVIDIA's container toolkit:

```bash
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt update && sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker
docker run --rm --gpus all ubuntu nvidia-smi   # should show the GPU again
```

## 4. The private repository

Create a **private** repository `pemu-builds` on GitHub (Claude prepares its
workflow files; it only checks out the public PEMU repository and runs jobs
on the runner labelled `home-pc`).

## 5. Register the runner (you do this step: it uses a one-time token)

On GitHub: `pemu-builds` → **Settings → Actions → Runners → New self-hosted
runner** → choose **Linux, x64**. Copy the commands it shows into Ubuntu, but
when you reach `./config.sh`, add labels and run it unattended:

```bash
./config.sh --url https://github.com/<you>/pemu-builds --token <TOKEN-FROM-THE-PAGE> \
  --labels home-pc,gpu,ryzen --name home-pc --unattended
sudo ./svc.sh install && sudo ./svc.sh start     # runs as a background service
```

The token is single-use and expires after an hour; do not paste it into chat.
On GitHub the runner should now show as **Idle** (green).

## 6. Test

Claude dispatches a small test job, then a full layout and a neural-net
training run, and compares their times with GitHub's own machines.

## Safety rules

- The runner is attached **only** to the private `pemu-builds` repository.
  Never add it to the public repository.
- Jobs run in Docker containers, not with access to your Windows files.
- No passwords or tokens are stored in the workflows.
- To pause it: in Ubuntu, `sudo ./svc.sh stop` (in the runner folder). To
  remove it: `./config.sh remove` and delete it on the GitHub Runners page.
