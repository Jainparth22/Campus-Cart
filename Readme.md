# CampusCart — Campus Service Management Platform

CampusCart is a web-based platform designed to automate and streamline essential campus services — groceries, stationery, and printing — for students at **VIT Bhopal University**. Built with a clean role-based architecture, it connects Students, Service Providers, and Admins on a single platform. This project was developed by **Group 49** during the **2024–25 Interim Semester**.

---

## 🌟 Features

### For Students
- Browse **Grocery**, **Stationery**, and **Printing** service catalogs
- Add items to cart with quantity controls
- Place orders with **COD** or **Campus Wallet** payment (a simulated balance); one order per service provider
- Upload documents for **printing orders** (required; PDF, Word, text or image up to 5 MB)
- Order status tracking (Pending → Accepted → Completed, or Rejected / Cancelled)
- **Cancel** pending orders, with wallet refund
- **Rate** completed orders with an interactive ⭐ star widget and optional review
- **Forgot Password** by a single-use link sent to your email (needs SMTP settings)
- Notifications center with unread badge counts

### For Service Providers (SSP)
- View **only their own** order requests (vendor-scoped, multi-vendor compatible)
- **Download attached print files** directly from order request cards
- Accept orders with ETA or reject with one click
- Mark active orders as Completed
- Manage their own **catalog** (add, edit, delete items per category)
- Per-vendor **statistics dashboard**: revenue, completed/pending/cancelled orders, average star rating
- Report problems to admin

### For Admins
- Full platform oversight: users, orders, catalog, revenue
- Verify or reject pending Service Provider registrations
- Resolve problem reports with replies (notifies user automatically)
- Send broadcast or targeted notifications to any user(s)

---

## 🏗 Project Structure

```
CampusCart/
├── ssp/
│   ├── __init__.py          # App factory — creates Flask app, DB, uploads dir
│   ├── auth.py              # Auth blueprint: login, register, forgot/reset password
│   ├── models.py            # SQLAlchemy models: Users, Orders, OrderItems, Catalog, etc.
│   ├── orders.py            # Order status rules, refunds
│   ├── mail.py              # Reset emails
│   ├── views.py
│   ├── routes/
│   │   ├── student.py       # Student blueprint
│   │   ├── ssp.py           # Service Provider blueprint (vendor-scoped)
│   │   └── admin.py         # Admin blueprint
│   └── templates/
│       ├── base.html
│       ├── login.html
│       ├── register.html
│       ├── forgot_password.html
│       ├── resetpass.html
│       ├── student/
│       ├── service_professional/
│       └── admin/
├── instance/
│   ├── database.db          # SQLite DB (auto-created)
│   └── uploads/             # Private print files
├── tests/
├── run.py                   # Entry point
├── seed.py                  # Database seed script
├── requirements.txt
├── Procfile                 # Render/Heroku deployment
└── render.yaml              # Render deployment config
```

---

## 🚀 Routes Reference

### Authentication (`/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET/POST | `/` | Login |
| GET/POST | `/register` | Register (student or service provider) |
| GET | `/logout` | Logout |
| GET/POST | `/forgot-password` | Ask for a reset link |
| GET/POST | `/reset-password/<token>` | Set a new password |
| GET | `/files/order/<id>` | Print file, for the student, the assigned provider or the admin |

### Student (`/student/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/student/home` | Student dashboard |
| GET | `/student/grocery` | Browse grocery catalog |
| GET | `/student/stationary` | Browse stationery catalog |
| GET | `/student/printing` | Browse printing services |
| POST | `/student/add_to_cart` | Add item to cart |
| GET | `/student/cart` | View cart |
| POST | `/student/confirm_order` | Place order (with optional file upload) |
| POST | `/student/cancel_order/<id>` | Cancel pending order |
| POST | `/student/rate_order/<id>` | Rate completed order |
| GET | `/student/orders` | View active & past orders |
| GET | `/student/notifications` | Notifications |
| GET/POST | `/student/profile` | View/edit profile |
| GET/POST | `/student/report_prblm` | Report a problem |

### Service Provider (`/ssp/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/ssp/dashboard` | Vendor dashboard (per-vendor stats) |
| GET | `/ssp/order_requests` | View pending orders for this vendor |
| POST | `/ssp/update_order_status/<id>` | Accept or reject an order |
| GET | `/ssp/active_orders` | View active orders |
| POST | `/ssp/complete_order/<id>` | Mark order as completed |
| GET/POST | `/ssp/edit_catalog` | Manage this vendor's catalog |
| POST | `/ssp/delete_catalog_item/<id>` | Soft-delete a catalog item |
| GET | `/ssp/feedback` | View per-vendor stats & ratings |
| GET | `/ssp/notifications` | Notifications |
| GET/POST | `/ssp/profile` | View/edit profile |
| GET/POST | `/ssp/report` | Report a problem |

### Admin (`/admin/`)
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/admin/dashboard` | Admin dashboard |
| GET | `/admin/verify-users` | Pending SP verifications |
| POST | `/admin/approve_user/<id>` | Approve a service provider |
| POST | `/admin/reject_user/<id>` | Reject & delete a service provider |
| GET | `/admin/orders` | All orders |
| GET | `/admin/users` | All users |
| GET | `/admin/catalog` | Full platform catalog |
| GET | `/admin/resolve-problems` | Open problem reports |
| POST | `/admin/reply_report/<id>` | Reply & resolve a report |
| GET | `/admin/send_notification` | Notification composer |
| POST | `/admin/add_notification` | Send notification |

---

## 🗄 Database Models

| Model | Key Fields |
|-------|------------|
| `Users` | `id`, `email`, `name`, `password`, `role_id` (1=Student, 2=SSP, 3=Admin), `is_verified`, `wallet_balance`, `service_type` |
| `Orders` | `id`, `user_id`, `ssp_id`, `status`, `total_price`, `payment_mode`, `file_path`, `rating`, `review` |
| `OrderItems` | `id`, `order_id`, `product_name`, `quantity`, `price`, `total_price` |
| `Catalog` | `id`, `service_professional_id`, `item_name`, `price`, `stock`, `category`, `status` |
| `Carts` | `id`, `user_id`, `product_name`, `quantity`, `price`, `status` |
| `Notifications` | `id`, `user_id`, `message`, `is_read`, `event_type` |
| `ProblemReport` | `id`, `user_id`, `description`, `admin_reply`, `status` |

---

## 🛠 Setup

Python 3.10 or newer.

```bash
git clone https://github.com/Jainparth22/Campus-Cart.git
cd Campus-Cart
python -m venv venv
venv\Scriptsctivate          # macOS/Linux: source venv/bin/activate
pip install -r requirements-dev.txt
```

Choose an admin password and a demo password, then seed and run:

```bash
set ADMIN_PASSWORD=<your choice>        # macOS/Linux: export ADMIN_PASSWORD=...
set DEMO_PASSWORD=<6+ characters>
python seed.py
python run.py
```

Open http://127.0.0.1:8080. The admin is `admin@campuscart.com`. Demo accounts are `student@demo.test`, `student2@demo.test`, `store@campuscart.com` and `print@campuscart.com`.

`python seed.py` refuses to run if there are already users; `--reset` erases everything first.
Delete an `instance/database.db` made by an earlier version, because the tables changed.

**Tests:** `pytest`

## ☁️ Deployment

`Dockerfile`, `Procfile` and `render.yaml` start the app with gunicorn. Set `SECRET_KEY` and `ADMIN_PASSWORD`, and `COOKIE_SECURE=1` behind HTTPS. The database and uploaded files live in `instance/`, which needs a persistent disk; without one, data is lost on every restart.

## 🔒 Security

- Passwords hashed with `flask-bcrypt`; sessions with `flask-login`
- Role checks on every blueprint, ownership checks on orders and files
- CSRF tokens on every change
- Prices, stock and wallet balance decided by the server
- Not included: login rate limiting, email verification, database migrations, a real payment gateway

---

## 👥 Contributors

| Name | ID |
|------|----|
| Anusha Gupta | 23BCE10866 |
| Arnav Shukla | 23BCE10173 |
| Parth Jain | 23BCE10156 |
| Sabiha Khan | 23BCE11638 |
| Viya Sharma | 23BCE11351 |

---

## 📝 License

This project is licensed under the **MIT License**.

---

## 🙏 Acknowledgements

Special thanks to **Dr. Jay Prakash Maurya** and the faculty of VIT Bhopal University for their guidance and support throughout the development of this project.