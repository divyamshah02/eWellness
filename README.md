# E-Wellness
### Healthcare & Wellness Management Platform

A unified digital healthcare platform by **Ericson Healthcare TPA**, designed to simplify healthcare appointments, connect customers with service providers, and streamline healthcare operations through a centralized management system.

---

<div align="center">

**OPD · IPD · Diagnostics · Dental · Eye Care · Wellness Events**

</div>

## Overview

E-Wellness is a healthcare appointment and management platform that connects customers, healthcare service providers and Ericson's internal team through a single system.

The platform allows customers to discover nearby healthcare providers, explore available services, book appointments, make online payments and access their medical reports.

It also provides dedicated dashboards for service providers and internal staff to manage appointments, customer information, reports, events and financial operations.

## Key Features

### 🏥 Healthcare Services
- **OPD:** Book outpatient consultations with hospitals and clinics.
- **IPD:** Hospitalization-related service management.
- **Diagnostic Centers:** Book diagnostic tests and services.
- **Dental Check-up:** Access dental healthcare services.
- **Eye Check-up:** Book eye examinations and related services.

### 📍 Provider Discovery & Appointment Booking
- Location-based discovery of nearby hospitals, clinics and diagnostic centers.
- Search providers by name, city or location.
- View available services and pricing.
- Select appointment dates and available time slots.
- Unique appointment reference number for every booking.
- Appointment rescheduling and status tracking.

### 💳 Payments & Transactions
- Integrated online payment gateway.
- Secure payment verification.
- System-generated payment links for staff-created appointments.
- Payment status tracking.
- GST and vendor payable tracking.

### 👨‍⚕️ Service Provider Portal
- Dedicated vendor dashboard.
- View and manage assigned appointments.
- Update patient visit status.
- Add appointment remarks.
- Upload prescriptions and medical reports.
- Track appointment and report status.

### 📋 Staff Management Portal
- Customer onboarding and management.
- Vendor and branch management.
- Appointment creation and rescheduling.
- Staff hierarchy with HOD, Manager and Executive roles.
- Role-based access control.
- Excel-based bulk data uploads.
- External API integration for vendor data.

### 📄 Medical Reports & Security
- Secure medical report uploads and access.
- Four-digit customer passcode verification.
- Report-generation notifications.
- Restricted report access based on staff hierarchy.
- Executives can track report status without accessing actual reports.

### 🎟️ Events & Wellness Activities
- Create and manage webinars, yoga sessions and wellness events.
- Free and paid event registrations.
- Track customer payments and vendor payments.
- Generate vendor payable records for applicable events.

### 🔔 Notifications
- Appointment confirmation notifications.
- Appointment rescheduling updates.
- Report availability notifications.
- SMS and push notification support.

## User Roles

| Role | Access |
|---|---|
| Customer | Browse services, book appointments, make payments and access reports. |
| Service Provider | Manage appointments, update visit status and upload reports. |
| Executive | Manage assigned operational activities and track report status. |
| Manager | Staff operations and authorized medical report access. |
| HOD | Higher-level management and authorized report access. |

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Django |
| API Framework | Django REST Framework |
| Frontend | HTML, CSS, JavaScript |
| UI Framework | Bootstrap 5 |
| Database | Configured Django database |
| Authentication | Mobile OTP |
| Payments | Payment Gateway Integration |
| Integrations | External REST APIs |
| Notifications | SMS & Push Notifications |

## System Architecture

The platform follows a modular architecture with separate backend applications for different functional areas.

- **Backend:** Handles business logic, authentication, database operations and API endpoints.
- **Frontend:** Separate HTML and JavaScript pages rendered through Django.
- **API Communication:** Frontend communicates with backend APIs using the shared API caller utility.
- **Role Management:** Access and permissions are enforced through backend authentication and authorization.
- **Integrations:** Supports external service provider APIs and payment gateway communication.

## Project Objective

The objective of E-Wellness is to create a centralized healthcare ecosystem that simplifies appointment booking, improves coordination between customers and healthcare providers, and provides Ericson Healthcare TPA with better visibility and control over its healthcare operations.

---

<div align="center">

**E-Wellness**

*Healthcare, Connected.*

**Developed for Ericson Healthcare TPA**

</div>
