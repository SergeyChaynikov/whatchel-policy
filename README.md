# Whatchel Public Distribution & Signed Policy Channel

Public release mirror, signed OOB policy channel (`policy-latest`), drift canary, and signed APT repository for **Whatchel** (Windows 10/11 x64 & Ubuntu/Linux `amd64`/`arm64`). *(macOS is not supported.)*

## Latest Release: v6.3.1
- Windows ZIP: https://github.com/SergeyChaynikov/whatchel-policy/releases/download/v6.3.1/Whatchel-Win11-v6.3.1.zip
- Windows MSI: https://github.com/SergeyChaynikov/whatchel-policy/releases/download/v6.3.1/Whatchel-6.3.1-x64.msi
- Ubuntu ZIP: https://github.com/SergeyChaynikov/whatchel-policy/releases/download/v6.3.1/Whatchel-Ubuntu-v6.3.1.zip
- Debian packages: `whatchel_6.3.1_amd64.deb`, `whatchel_6.3.1_arm64.deb`

## Signed APT Repository (Ubuntu / Debian)
```bash
curl -fsSL https://sergeychaynikov.github.io/whatchel-policy/whatchel-archive-keyring.gpg | sudo tee /usr/share/keyrings/whatchel.gpg >/dev/null
echo "deb [signed-by=/usr/share/keyrings/whatchel.gpg] https://sergeychaynikov.github.io/whatchel-policy stable main" | sudo tee /etc/apt/sources.list.d/whatchel.list >/dev/null
sudo apt update && sudo apt install -y whatchel
```
Key fingerprint: `657D344282988E070D0631211621D660432D4A22`
