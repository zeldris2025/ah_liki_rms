# Ah Liki Sales and Marketing Management System: System Summary

*As of 23 November 2026.*

## 1. What the system is

The Sales and Marketing Management System (SMS) is Ah Liki Investment Corp's internal web system. It brings together:

- **Clients:** who they are, where they are, what they buy and who looks after them.
- **Sales:** corporate streams, our own sites, products and quantities, against targets and last year.
- **Field work:** orders and issues sent in by field executives (FE).
- **Marketing:** promotions, sponsorships, surveys and social media followers.
- **Office services:** company car bookings, HR records and the public careers portal.

Staff sign in, and their **access level** decides what they see. The only public part is Career Connect.

Sales figures are not live. They come from CSV uploads or are typed in, so they are as current as the last update. Amounts are in WST.

| I want to… | Go to | Address |
|---|---|---|
| See the overview | Dashboard | `/` |
| Find a client | All Clients | `/shops/` |
| See clients on a map | Ah Liki Atlas | `/atlas/` |
| Check sales against target | Corporate Sales | `/corporate-sales/` |
| Type in site sales | Corporate Sales → Sites Sales → Enter sites sales | `/corporate-sales/sites/` |
| Set targets | Corporate Sales → Set Targets | `/corporate-sales/targets/` |
| Place or follow an FE order | FE home, or FE Orders | `/fe/`, `/fe/orders/` |
| Book a car | Car Allocations | `/car-allocations/` |
| Manage vacancies and staff records | HR Dashboard | `/manage/career-connect/` |
| Download a report | Reports & Download | `/reports/` |
| Manage users and settings | Admin site | `/admin/` |

## 2. Who can do what

An access level is given by adding the user to a group in the admin site. A superuser (the admin) counts as a Manager.

### Access levels

| Level (group name) | For | What they get |
|---|---|---|
| Admin (superuser) | System administrators | Everything a Manager has, plus HR and the admin site |
| `Manager` | Management | All sales and marketing areas, imports and downloads |
| `Sales` | Sales staff | Clients, Corporate Sales, HORECA, Atlas, cars |
| `Marketing` | Marketing staff | Clients, promotions, sponsorships, surveys, FE ordering, Atlas, cars |
| `fe_boys` | Field executives | FE screens (their own orders and issues) and the Atlas |
| `Financial Controller` | Finance | Finance dashboard, read-only Atlas, Finance cars including approval |
| `Finance Staff` | Finance | Finance dashboard, read-only Atlas, Finance car bookings |
| `HR` | Human Resources | HR dashboard, employees, turnover, vacancies, applications |
| `Social` | Social media team | Social dashboard, numbers and analytics, read-only Atlas, office cars |
| `Product QTY Sales` | Quantity reporting | QTY dashboard, analytics, upload and report downloads |
| No group | Any other account | Read-only Atlas |

### Sales, Marketing and Managers compared

| Action | Manager or admin | Sales | Marketing |
|---|:-:|:-:|:-:|
| View and add clients | Yes | Yes | Yes |
| **Edit or delete clients, their details and photos** | **Yes** | No | No |
| Move client pins on the Atlas | Yes | Yes | Yes |
| View Corporate Sales | Yes | Yes ¹ | No |
| Set targets and type in site sales | Yes | Yes ² | No |
| View and add HORECA Clients | Yes | Yes | No |
| **Edit or delete HORECA Clients** | **Yes** | No | No |
| Promotions, sponsorships and surveys | Yes | No | Yes |
| FE orders, issues and product catalogue | Yes | No | Yes |
| Import surveys and sponsorships | Yes | No | Yes |
| Other bulk imports | Yes | No | No |
| Analytics, Monthly Sales, Product Sales | Yes | No | No |
| Social #s and Product QTY Sales | Yes | No | No |
| Reports, exports and template downloads | Yes | No | No |
| Book an office car | Yes | Yes | Yes |
| Approve office car bookings | Yes | No | No |

¹ A Sales user linked to a Sales Rep record sees only their own stream, plus everyone's percentage of this month's target.
² Only Sales users who are *not* linked to a Sales Rep record.

### Rules when someone has several groups

- Sales, Marketing and Manager combine: an area is open if any of those levels allows it.
- An office level takes priority over the Finance, HR, Social and Product QTY Sales restrictions.
- `fe_boys` takes priority over every group: that user gets the FE screens only, unless they are a superuser.
- The admin site needs **Staff status** and permissions as well as the Manager level. Superusers always have it.

## 3. The modules

### Dashboard and Analytics
- The dashboard is an executive overview: KPI cards (clients, corporate sales year to date, the latest month's sales, sales against target, sales against last year, live promotions, pending FE orders and operational alerts), corporate sales by month against target and last year, sales by stream and by customer type, the month's comparison with the month before and the same month last year, top clients, top products, our sites, FE operations, promotions, sponsorships, surveys and recorded social media followers. Each card links to the records behind it.
- Its filters (year, stream and month) only narrow what the person may already see. Each level sees only its own areas, and a rep linked to a Sales Rep record sees only their own stream.
- All its figures come from the same code as Corporate Sales, Analytics and Sites Sales (`shops/executive.py` uses `corporate`, `analytics` and `sites`). The month's projection is always labelled as a projection.
- Analytics (Managers) projects whether each stream will reach its target. It uses average sales per trading day, Monday to Saturday.

### Clients and Ah Liki Atlas
- A client has a customer code, name, customer type, contact, address, island, territory, email, programme flags (Tip Top, Taula Fridge, Talofa Voucher, Faakau.com) and labelled photos.
- The Atlas places clients by the village in their address. A pin placed by hand overrides that.
- The Atlas also shows company locations, which are maintained in the admin site.

### Corporate Sales
- **Streams:** each Sales Rep record has keywords. A client joins the first rep, in page order, with a keyword matching the client's Customer Type.
- **All:** every stream combined, with year to date, this month and past months, and a PNG download of the table. The sites summary is at the bottom.
- **Rep tabs:** monthly sales against last year and target, top clients and their top 10 products.
- **Sites Sales:** ALW HQ, ALW SAVAII, ALW VAITELE and ALW TAUFUSI. Sites don't use streams or customer types. Their sales are typed in or uploaded, and their targets are set by hand.
- **HORECA Clients:** a separate list of hotels, cafés and restaurants. It is not the same records as All Clients.

| Term | Meaning |
|---|---|
| Financial Target | Sales for the same period last year |
| Commercial Target | The target saved for the month. The calculator suggests last year + 15%, which can be changed |
| Variance | Actual − Target |
| Variance % | Variance ÷ Target × 100 |
| Year to date | Where some months have targets, only those months are compared |

### Product Sales and Product QTY Sales
- **Product Sales** reports value by product, with filters, pinned products, product groups, targets and an export.
- **Product QTY Sales** reports units, this year against a comparison year, with its own groups and targets.
- A QTY column in the Product Sales upload also fills Product QTY Sales.

### FE Ordering
1. A field executive picks a shop and products and places the order.
2. The order is saved with that day's prices and gets an `ORD-00001` style number.
3. The office is notified by email, Telegram and WhatsApp, whichever are set up. Failed WhatsApp messages are retried for up to a day while the retry process runs.
4. The office moves it to Confirmed, Delivered or Cancelled, and that day's sales CSV is rewritten.

Field executives can also report issues with a photo. The office marks them Open, In Progress or Resolved.

### Promotions, Sponsorships and Surveys
- **Promotions** are Upcoming, Active or Ended, worked out from their dates.
- **Sponsorships** record customer, type, cash or in-kind value, status, dates, notes and photos.
- **Surveys** hold responses by product, customer, period, price, quantity, location and region, with analysis charts.

### Social #s
Facebook and Instagram followers for Ah Liki Wholesale, Farmer Joe, Burger Bills, Natural Samoa Water and Ink Pro, recorded on Mondays and Saturdays.

### Car Allocations
- Office cars are 81, 82, Ringo and Ranger, approved by a Manager or admin.
- Finance cars are Raize 18 and Raize 17. Only Finance see them, and only a Financial Controller approves.
- A booking can be up to 31 days and cannot overlap another live booking for that car.
- A decline needs a comment. Changing the car or time sends a staff booking back for approval.
- Updates go to the bell in the system and by email.

### Career Connect and HR
- The public portal at `/career-connect/` is in English and Samoan and is opened from a printed QR code. It lists companies and vacancies and takes applications.
- Applications move through New, Reviewed, Interview, Offered, Hired or Unsuccessful. Applicant files are stored privately.
- HR keep the employee list and weekly staff turnover per company (leavers ÷ employees × 100).
- The `Career Connect Admin` group is an add-on for Sales, Marketing or Manager users and does nothing on its own. It adds QR code printing and also opens the HR pages, including employees and applications. Superusers have both already.

### Audit log
The admin site records who added, changed or deleted what, with old and new values. It does not record scripts, migrations, public applications or bulk database updates.

## 4. Getting data in

| Upload | Required columns | Matched on | Uploading again |
|---|---|---|---|
| Clients | Customer Code, Name | Customer Code | Updates. Blank cells keep existing values |
| Monthly Sales | Customer Code, Month, Sales | Client + month | Replaces the total |
| Product Sales | Product Code, Product Name, Date (YY-MM), Total Sales | Product + month | Replaces the total |
| Customer Product Sales | Customer Code, Product Code, Product Name, Date (YY-MM), Sales | Client + product + month | Replaces the total |
| Sites Sales | Site Name, Month, Total Sales | Site + month | Replaces the total, including typed figures |
| Product QTY Sales | Product Code, Month, QTY | Product + month | Replaces the quantity |
| Sponsorships | See the template | Customer + type + start date | Updates. Blank cells keep existing values |
| FE products | Product No or Product Name | Number, then name | Updates where the file has a value |
| Social #s | Date, Company, follower counts | Company + date | Updates. Blank cells keep existing values |
| HR employees | First name, Company | Company + employee ID, or name | Updates. **Blank cells clear text fields.** One bad row cancels the file |
| Survey responses | See the template | Not matched | **Adds the rows again** |

Upload clients before their sales, because sales rows with an unknown Customer Code are skipped.

## 5. Getting data out

- **Reports & Download:** clients, monthly sales, corporate, HORECA, promotions and sponsorships.
- **Page exports:** client lists, Product Sales, Product QTY Sales, the FE catalogue, FE sales and the HR employee list.
- **Daily FE files:** one CSV per day in `exports/orders` under the data folder.

## 6. Looking after the system

| Task | Where |
|---|---|
| Add a user or change their level | Admin → Users → Groups |
| Add a rep or change their keywords | Admin → Sales reps |
| Link a rep to their login | Admin → Sales reps → User |
| Add, rename, recolour or hide a site | Admin → Sites |
| Edit company map locations | Admin → Company locations |
| Edit careers portal content and recipients | Admin → Career Connect |
| See who changed something | Admin → Audit log |

## 7. Technical overview

| Part | Used |
|---|---|
| Application | Python and Django 5.2, server-rendered templates |
| Database | SQLite, one file, so one server instance |
| Front end | Bootstrap 5.3, Chart.js 4.4, Leaflet 1.9, served from the app's own static files (`shops/static/vendor/VERSIONS.md`). Shared look: `shops/static/sms/` |
| Map tiles | OpenStreetMap and Esri World Imagery |
| Server | Gunicorn and WhiteNoise |
| Hosting | Azure App Service. Docker Compose for local use |
| Integrations | Microsoft 365 email (Graph), Telegram, WhatsApp through WAHA |

### Code layout

| Folder | Responsibility | Main records |
|---|---|---|
| `shops` | Core: clients, sales, targets, marketing, imports, access rules | Shop (a client), Business (HORECA), MonthlySales, SalesRep, SalesTarget, Site, SiteSales, SiteTarget, ProductSales |
| `fe_orders` | FE ordering, catalogue, notifications | Product, Order, OrderItem, Issue |
| `retail_atlas` | Map | ShopLocation, CompanyLocation |
| `car_allocations` | Cars and the bell | Booking, Notification |
| `career_connect` | Careers portal and HR | Company, Department, Role, ExpressionOfInterest, Employee, StaffTurnover |
| `social` | Follower numbers | SocialCount |
| `aj_sales` | Product QTY Sales | QtySales, QtyTarget, QtyProductGroup |
| `audit` | Change log | AuditEntry |
| `retail_management_system` | Settings and root URLs | None |

### How access is enforced
- `fe_orders/access.py` limits field executives to their screens.
- `shops/access.py` handles every other level. `AREAS` lists the URL names in each area and `BLOCKED` lists the areas closed to each office level.
- Templates use `access.<area>` to hide buttons. The middleware is what refuses the request.
- **A new URL that is not in an area is open to Sales, Marketing and Managers.** Add it to `AREAS` when it should be restricted.

### Running and testing
From the `retail_management_system` folder that contains `manage.py`:

```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
python manage.py test          # every app's tests
```

For Docker, use `docker compose up --build`. See [README.md](README.md).

### Commands

| Command | Purpose |
|---|---|
| `python manage.py export_sales --date YYYY-MM-DD` | Rebuild a day's FE sales file |
| `python manage.py office365 check` or `test --to <email>` | Check or test email |
| `python manage.py telegram chats` or `test` | Find the chat ID or test Telegram |
| `python manage.py whatsapp groups`, `test` or `retry --loop` | Find the group, test or retry WhatsApp |

`populate_demo_data`, `populate_demo_promotions` and `remove_duplicate_shops` change or delete data. Don't run them on the live system.

### Configuration
Settings come from environment variables, or `.env` locally. [.env.example](.env.example) lists the main ones.

- **Core:** `SECRET_KEY`, `DEBUG`, `SITE_URL`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`
- **Storage:** `DATA_DIR`, `DATABASE_PATH`, `MEDIA_ROOT`, `PRIVATE_MEDIA_ROOT`, `SALES_EXPORT_DIR`
- **Email:** the `OFFICE365_*` settings
- **Messaging:** `TELEGRAM_*`, `WAHA_*`, `WHATSAPP_ORDERS_CHAT_ID`
- **Portal and time:** `CAREER_CONNECT_URL`, `CAR_TIME_ZONE`, `CAREER_CONNECT_TIME_ZONE`

### Deployment
- **A push to `main` deploys to the production Azure app** through GitHub Actions. The workflow doesn't run the tests, so run them before pushing.
- On startup the app applies database migrations and collects static files.
- Live data is in `/home/data` (database, uploads, private files, exports) and survives deployments.
- Back up `/home/data`. Setup steps are in [DEPLOY_AZURE.md](DEPLOY_AZURE.md).

## 8. Known limits

- SQLite means the app must not be scaled out to several instances.
- Azure ends requests after 230 seconds, so split very large uploads.
- The general time zone is UTC, 13 hours behind Samoa. On the live server "today" and "this month" change at 1 pm Samoa time on most pages. Car Allocations and vacancy expiry use Samoa time.
- The map tiles (OpenStreetMap and Esri) need internet access; the Atlas says so when they can't load. Charts, styling and fonts work without it.
- Our sites, car names, social companies and promotion companies are separate lists. Sites are edited in the admin site, while the other three are set in code.
