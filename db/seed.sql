INSERT INTO categories (name, description) VALUES
    ('Electronics', 'Gadgets and devices'),
    ('Books', 'Printed and digital books'),
    ('Home', 'Things for the house'),
    ('Toys', 'Games and toys');

INSERT INTO products (name, description, price, stock, category_id) VALUES
    ('Wireless Mouse', 'Bluetooth mouse', 19.99, 50, (SELECT id FROM categories WHERE name = 'Electronics')),
    ('USB-C Cable', '1 meter cable', 7.50, 3, (SELECT id FROM categories WHERE name = 'Electronics')),
    ('Mechanical Keyboard', 'Blue switches', 89.00, 12, (SELECT id FROM categories WHERE name = 'Electronics')),
    ('Python Basics', 'Beginner book', 29.90, 25, (SELECT id FROM categories WHERE name = 'Books')),
    ('SQL Handbook', 'Queries explained', 34.50, 2, (SELECT id FROM categories WHERE name = 'Books')),
    ('Desk Lamp', 'LED lamp', 24.00, 8, (SELECT id FROM categories WHERE name = 'Home')),
    ('Coffee Mug', 'Ceramic mug', 9.25, 100, (SELECT id FROM categories WHERE name = 'Home')),
    ('Puzzle 1000', '1000 piece puzzle', 15.00, 0, (SELECT id FROM categories WHERE name = 'Toys')),
    ('Building Blocks', 'Set of 200 blocks', 39.99, 5, (SELECT id FROM categories WHERE name = 'Toys')),
    ('Notebook', 'No category yet', 3.20, 40, NULL);
