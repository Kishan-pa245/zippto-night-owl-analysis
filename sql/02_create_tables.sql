USE zippto_night_owl;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS experiment_assignment;
DROP TABLE IF EXISTS cost_rider_by_hour;
DROP TABLE IF EXISTS cost_sheet;
DROP TABLE IF EXISTS data_quality_audit;
DROP TABLE IF EXISTS riders;
DROP TABLE IF EXISTS stores;
DROP TABLE IF EXISTS customers;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE customers (
  customer_id VARCHAR(20) PRIMARY KEY,
  city VARCHAR(50) NOT NULL,
  signup_date DATE NOT NULL
) ENGINE=InnoDB;

CREATE TABLE stores (
  store_id VARCHAR(20) PRIMARY KEY,
  city VARCHAR(50) NOT NULL,
  night_enabled BOOLEAN NOT NULL
) ENGINE=InnoDB;

CREATE TABLE riders (
  rider_id VARCHAR(20) PRIMARY KEY,
  city VARCHAR(50) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE experiment_assignment (
  customer_id VARCHAR(20) PRIMARY KEY,
  experiment_group VARCHAR(20) NOT NULL,
  assigned_at DATE NOT NULL,
  CONSTRAINT fk_experiment_customer FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
) ENGINE=InnoDB;

CREATE TABLE cost_rider_by_hour (
  hour TINYINT UNSIGNED PRIMARY KEY,
  rider_cost_per_order DECIMAL(10,2) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE cost_sheet (
  gross_margin_on_goods DECIMAL(6,4) NOT NULL,
  packaging_cost_per_order DECIMAL(10,2) NOT NULL,
  night_store_cost_per_store_per_night_inr DECIMAL(10,2) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE data_quality_audit (
  metric VARCHAR(100) PRIMARY KEY,
  metric_value BIGINT NOT NULL
) ENGINE=InnoDB;

CREATE TABLE orders (
  order_id VARCHAR(30) PRIMARY KEY,
  customer_id VARCHAR(20) NOT NULL,
  store_id VARCHAR(20) NOT NULL,
  rider_id VARCHAR(20) NOT NULL,
  city VARCHAR(50) NOT NULL,
  created_at VARCHAR(30),
  source_system VARCHAR(30),
  status VARCHAR(20) NOT NULL,
  gmv DECIMAL(12,2) NOT NULL,
  discount DECIMAL(12,2) NOT NULL,
  delivery_fee DECIMAL(12,2) NOT NULL,
  promo_code VARCHAR(30),
  promised_minutes INT,
  delivered_minutes DECIMAL(8,2),
  is_test BOOLEAN NOT NULL,
  created_at_ist DATETIME NOT NULL,
  CONSTRAINT fk_order_customer FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
  CONSTRAINT fk_order_store FOREIGN KEY (store_id) REFERENCES stores(store_id),
  CONSTRAINT fk_order_rider FOREIGN KEY (rider_id) REFERENCES riders(rider_id),
  INDEX idx_orders_status_time (status, created_at_ist),
  INDEX idx_orders_city (city),
  INDEX idx_orders_customer (customer_id)
) ENGINE=InnoDB;
