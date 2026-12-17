# Pilot Runbook

This runbook covers setting up the server PC and running the 3 to 4 employee pilot.

## 1. Prepare the Server PC

1. **Set a fixed IP address** on the office network (in Windows Network Settings or via router DHCP reservation) so the extension always reaches the same address, for example `http://192.168.1.50:8000`.
2. **Open port 8000 on the Private firewall profile** (run PowerShell as Administrator):
   ```powershell
   New-NetFirewallRule -DisplayName "Employee Agent Server" -Direction Inbound -Protocol TCP -LocalPort 8000 -Profile Private -Action Allow
   ```
3. **Turn off sleep** on the server PC (Windows Settings -> System -> Power & sleep -> Never) so scheduled reports at 18:00 and 09:00 run on time.
4. **Make sure Ollama starts and the model is pulled**:
   ```powershell
   ollama serve
   ollama pull qwen2.5:7b
   ```
5. **Install the startup task** (run PowerShell as Administrator from the repo root):
   ```powershell
   .\scripts\install_startup_task.ps1
   ```
   Or start the server manually with:
   ```powershell
   .\scripts\run_server.ps1
   ```

## 2. First-Time Setup Order

1. Create an admin account (if not already created):
   ```powershell
   cd server
   python -m app.cli create-admin
   ```
2. Sign in at `http://<server-ip>:8000/admin/login`.
3. Create **Roles** on `/admin/roles`.
4. Add **Work sites** on `/admin/work-sites` (both "All roles" and per-role rules).
5. Create **Employees** on `/admin/employees` and note each employee's 6-digit code.
6. Package the browser extension with the server address:
   ```powershell
   .\scripts\package_extension.ps1 -ServerUrl http://<server-ip>:8000
   ```
7. Install the extension on each pilot employee's PC (see [EXTENSION_INSTALL.md](EXTENSION_INSTALL.md)) and enter their 6-digit code in the popup.

## 3. Daily Check List

- Open `/admin` and check that each pilot employee has a recent **Last upload** timestamp.
- Open `/admin/reports` after 18:00 (and after 09:00 next morning) to confirm daily reports were generated.
- Check `/health/db` if anything looks offline.

## 4. Backup & Retention Routine

- Run a daily backup:
  ```powershell
  .\scripts\backup.ps1
  ```
- Test restoring into a scratch database regularly:
  ```powershell
  .\scripts\restore.ps1 -BackupFile .\backups\employee_agent_YYYY-MM-DD_HHMMSS.sql -DatabaseUrl postgresql://postgres:postgres@localhost:5432/employee_agent_scratch
  ```
- Purge old usage rows beyond `RETENTION_DAYS` (default 400):
  ```powershell
  cd server
  python -m app.cli purge
  ```

## 5. Final Acceptance Checklist

- [ ] Two real PCs upload for a full working day
- [ ] The 18:00 report appears for both, and the 09:00 refresh runs next morning
- [ ] The admin filters and CSV work on real data
- [ ] A backup is restored into a scratch database successfully
- [ ] Every pilot employee has read the consent notice, and HR or legal has approved it
