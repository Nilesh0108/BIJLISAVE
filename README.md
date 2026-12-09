# BijliSave — Intelligent Electricity Theft & Consumption Anomaly Detection System

BijliSave is a Python/Flask decision-support web platform for electricity distribution companies (DISCOMs) to analyze historical consumption, detect unusual patterns using Machine Learning (Isolation Forest) and statistical Z-score methods, prioritize field inspections by risk score, visualize geographic hotspots, and export PDF/Excel reports.

## Quick Start

1. **Install dependencies (optional if using core environment):**
   ```bash
   pip install -r requirements.txt
   ```
2. **Run the application (auto-initializes SQLite demo database, synthetic dataset, and initial ML model):**
   ```bash
   python app.py
   ```
   Open `http://localhost:5000` in your browser.

3. **Demo Credentials:**
   - **Admin:** `admin@bijlisave.in` / `Admin@123`
   - **Officer:** `officer@bijlisave.in` / `Officer@123`
   - **Inspector:** `inspector@bijlisave.in` / `Inspector@123`

## MySQL 8 Configuration

By default, BijliSave uses SQLite (`database/bijlisave.db`) for zero-setup execution. To connect to MySQL 8:
1. Run `database/schema.sql` on your MySQL 8 server.
2. Set environment variables:
   ```bash
   export DB_BACKEND=mysql
   export MYSQL_HOST=localhost
   export MYSQL_PORT=3306
   export MYSQL_USER=root
   export MYSQL_PASSWORD=your_password
   export MYSQL_DATABASE=bijlisave_db
   ```

## Running Tests

```bash
python -m unittest discover -s tests -v
# or with pytest:
pytest -v
```
