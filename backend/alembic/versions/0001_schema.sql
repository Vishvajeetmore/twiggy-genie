CREATE TABLE users (
    id SERIAL NOT NULL,
    email VARCHAR(320) NOT NULL,
    password_hash TEXT NOT NULL,
    city VARCHAR(80),
    address TEXT,
    diet VARCHAR(16) NOT NULL,
    allergens JSON NOT NULL,
    default_budget INTEGER,
    PRIMARY KEY (id),
    UNIQUE (email)
);

CREATE TABLE restaurants (
    id VARCHAR(8) NOT NULL, 
    name TEXT NOT NULL, 
    city VARCHAR(80) NOT NULL, 
    cuisine VARCHAR(80) NOT NULL, 
    description TEXT NOT NULL, 
    lat NUMERIC(9, 5) NOT NULL, 
    lng NUMERIC(9, 5) NOT NULL, 
    rating NUMERIC(2, 1) NOT NULL, 
    open_hours VARCHAR(32) NOT NULL, 
    is_open BOOLEAN NOT NULL, 
    price_band INTEGER NOT NULL, 
    PRIMARY KEY (id)
);

CREATE INDEX ix_restaurants_cuisine ON restaurants (cuisine);

CREATE INDEX ix_restaurants_city ON restaurants (city);

CREATE TABLE auth_tokens (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    token_hash VARCHAR(64) NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id), 
    UNIQUE (token_hash)
);

CREATE INDEX ix_auth_tokens_user_id ON auth_tokens (user_id);

CREATE TABLE dishes (
    id VARCHAR(8) NOT NULL, 
    restaurant_id VARCHAR(8) NOT NULL, 
    name TEXT NOT NULL, 
    veg_type VARCHAR(16) NOT NULL, 
    jain_friendly BOOLEAN NOT NULL, 
    spice_level INTEGER NOT NULL, 
    allergens JSON NOT NULL, 
    price INTEGER NOT NULL, 
    prep_minutes INTEGER NOT NULL, 
    rating NUMERIC(2, 1) NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(restaurant_id) REFERENCES restaurants (id)
);

CREATE INDEX ix_dishes_restaurant_id ON dishes (restaurant_id);

CREATE TABLE carts (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    version INTEGER NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_carts_user_id ON carts (user_id);

CREATE UNIQUE INDEX ix_one_active_cart_per_user ON carts (user_id) WHERE status = 'active';

CREATE TABLE cart_items (
    id SERIAL NOT NULL, 
    cart_id INTEGER NOT NULL, 
    dish_id VARCHAR(8) NOT NULL, 
    quantity INTEGER NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (cart_id, dish_id), 
    FOREIGN KEY(cart_id) REFERENCES carts (id), 
    FOREIGN KEY(dish_id) REFERENCES dishes (id)
);

CREATE INDEX ix_cart_items_cart_id ON cart_items (cart_id);

CREATE TABLE orders (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    cart_id INTEGER NOT NULL, 
    status VARCHAR(32) NOT NULL, 
    total INTEGER NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(user_id) REFERENCES users (id), 
    UNIQUE (cart_id), 
    FOREIGN KEY(cart_id) REFERENCES carts (id)
);

CREATE INDEX ix_orders_user_id ON orders (user_id);

CREATE TABLE order_confirmations (
    id_hash VARCHAR(64) NOT NULL, 
    user_id INTEGER NOT NULL, 
    cart_id INTEGER NOT NULL, 
    cart_version INTEGER NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    used_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id_hash), 
    FOREIGN KEY(user_id) REFERENCES users (id), 
    FOREIGN KEY(cart_id) REFERENCES carts (id)
);

CREATE INDEX ix_order_confirmations_user_id ON order_confirmations (user_id);

CREATE TABLE order_items (
    id SERIAL NOT NULL, 
    order_id INTEGER NOT NULL, 
    dish_id VARCHAR(8) NOT NULL, 
    quantity INTEGER NOT NULL, 
    unit_price INTEGER NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(order_id) REFERENCES orders (id), 
    FOREIGN KEY(dish_id) REFERENCES dishes (id)
);

CREATE INDEX ix_order_items_order_id ON order_items (order_id);
