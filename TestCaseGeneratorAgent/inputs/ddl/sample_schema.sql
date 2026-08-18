-- Sample database DDL for the TestCaseGeneratorAgent.

CREATE TABLE dim_customer (
    customer_id      INT NOT NULL PRIMARY KEY,
    customer_code    VARCHAR(20) NOT NULL UNIQUE,
    customer_name    VARCHAR(120) NOT NULL,
    email            VARCHAR(160),
    country_code     CHAR(2) DEFAULT 'US',
    created_at       TIMESTAMP NOT NULL
);

CREATE TABLE fact_customer_purchase (
    purchase_id      BIGINT NOT NULL PRIMARY KEY,
    customer_id      INT NOT NULL,
    purchase_date    DATE NOT NULL,
    amount           DECIMAL(12,2) NOT NULL,
    currency_code    CHAR(3) DEFAULT 'USD',
    discount_pct     DECIMAL(5,2),
    FOREIGN KEY (customer_id) REFERENCES dim_customer(customer_id)
);
