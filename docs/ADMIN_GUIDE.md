# Admin Guide

This guide explains how to use the Employee Agent admin portal.

## Signing In

- Go to `http://<server-ip>:8000/admin/login` and sign in with your admin username and password.

## Dashboard (`/admin`)

- Shows today's **Work sites** time, **Other sites** time, and **Last upload** time for each active employee.
- Employees who have not uploaded today are marked so you can spot connectivity or extension issues early.

## Roles (`/admin/roles`)

- Add or remove job roles (for example, `Annotator`, `Reviewer`).

## Work Sites (`/admin/work-sites`)

- Add bare domains such as `superannotate.com`.
- Choose **All roles** if every employee uses the site for work, or pick a specific role.
- Changing rules re-sorts history when pages and reports are built.

## Employees (`/admin/employees`)

- Add an employee and assign their role. The system generates a **6-digit code** that never expires.
- Give the code to the employee to type once into the browser extension popup and to sign in at `/login`.
- You can **Regenerate** a code, **Revoke** it, **Re-enable** it, or mark an employee as **Left** (which stops their code from working).

## Usage & CSV (`/admin/usage`)

- Filter usage by date range, role, employee, site name, group (`Work` or `Other`), and minimum minutes.
- Click **Download CSV** to export the filtered rows.

## Reports (`/admin/reports`)

- Daily reports run automatically at **18:00** and refresh at **09:00** the next morning.
- Monthly reports run automatically on the **1st of each month**.
- You can also generate a daily, monthly, or custom date-range report on demand.
