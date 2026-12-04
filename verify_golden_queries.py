# verify_golden_queries.py
import sys
from db import get_connection

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

GOLDEN_QUERIES = {
    "BASIC-01": "SELECT COUNT(*) FROM customer;",
    "BASIC-02": "SELECT first_name, last_name FROM customer;",
    "BASIC-03": "SELECT COUNT(*) FROM film;",
    "BASIC-04": "SELECT name FROM category;",
    "BASIC-05": "SELECT first_name, last_name FROM actor WHERE last_name = 'DAVIS';",
    "BASIC-06": "SELECT AVG(rental_rate) FROM film;",
    "BASIC-07": "SELECT COUNT(*) FROM store;",
    "BASIC-08": "SELECT DISTINCT ci.city FROM customer c JOIN address a ON c.address_id = a.address_id JOIN city ci ON a.city_id = ci.city_id;",
    
    "INTER-01": "SELECT c.customer_id, c.first_name, c.last_name, SUM(p.amount) AS total_spent FROM customer c JOIN payment p ON c.customer_id = p.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spent DESC LIMIT 10;",
    "INTER-02": "SELECT title, rental_rate FROM film WHERE rental_rate = (SELECT MAX(rental_rate) FROM film);",
    "INTER-03": "SELECT c.name, COUNT(fc.film_id) AS film_count FROM category c JOIN film_category fc ON c.category_id = fc.category_id GROUP BY c.name;",
    "INTER-04": "SELECT c.name, AVG(f.length) AS avg_length FROM category c JOIN film_category fc ON c.category_id = fc.category_id JOIN film f ON fc.film_id = f.film_id GROUP BY c.name;",
    "INTER-05": "SELECT a.actor_id, a.first_name, a.last_name, COUNT(fa.film_id) AS film_count FROM actor a JOIN film_actor fa ON a.actor_id = fa.actor_id GROUP BY a.actor_id, a.first_name, a.last_name ORDER BY film_count DESC LIMIT 10;",
    "INTER-06": "SELECT c.customer_id, c.first_name, c.last_name FROM customer c LEFT JOIN rental r ON c.customer_id = r.customer_id WHERE r.rental_id IS NULL;",
    "INTER-07": "SELECT f.film_id, f.title, COUNT(r.rental_id) AS rental_count FROM film f JOIN inventory i ON f.film_id = i.film_id JOIN rental r ON i.inventory_id = r.inventory_id GROUP BY f.film_id, f.title ORDER BY rental_count DESC LIMIT 10;",
    "INTER-08": "SELECT s.store_id, SUM(p.amount) AS total_revenue FROM payment p JOIN staff st ON p.staff_id = st.staff_id JOIN store s ON st.store_id = s.store_id GROUP BY s.store_id;",
    "INTER-09": "SELECT TO_CHAR(rental_date, 'YYYY-MM') AS rental_month, COUNT(*) AS total_rentals FROM rental GROUP BY rental_month ORDER BY rental_month;",
    "INTER-10": "SELECT ci.city, COUNT(c.customer_id) AS customer_count FROM customer c JOIN address a ON c.address_id = a.address_id JOIN city ci ON a.city_id = ci.city_id GROUP BY ci.city_id, ci.city ORDER BY customer_count DESC LIMIT 1;",
    "INTER-11": "SELECT c.customer_id, c.first_name, c.last_name, SUM(p.amount) AS total_spent FROM customer c JOIN payment p ON c.customer_id = p.customer_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING SUM(p.amount) > (SELECT AVG(customer_total) FROM (SELECT SUM(amount) AS customer_total FROM payment GROUP BY customer_id) AS sub);",
    "INTER-12": "SELECT f.film_id, f.title FROM film f WHERE f.film_id NOT IN (SELECT DISTINCT i.film_id FROM inventory i JOIN rental r ON i.inventory_id = r.inventory_id);",

    "ADV-01": "SELECT c.customer_id, c.first_name, c.last_name, SUM(p.amount) AS total_spending, COUNT(DISTINCT r.rental_id) AS rental_count FROM customer c JOIN payment p ON c.customer_id = p.customer_id JOIN rental r ON c.customer_id = r.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spending DESC LIMIT 5;",
    "ADV-02": "SELECT c.name AS category_name, SUM(p.amount) AS total_revenue, COUNT(DISTINCT r.rental_id) AS total_rentals, AVG(f.rental_rate) AS avg_rental_rate FROM category c JOIN film_category fc ON c.category_id = fc.category_id JOIN film f ON fc.film_id = f.film_id JOIN inventory i ON f.film_id = i.film_id JOIN rental r ON i.inventory_id = r.inventory_id JOIN payment p ON r.rental_id = p.rental_id GROUP BY c.category_id, c.name;",
    "ADV-03": "SELECT a.actor_id, a.first_name, a.last_name, COUNT(fa.film_id) AS film_count FROM actor a JOIN film_actor fa ON a.actor_id = fa.actor_id GROUP BY a.actor_id, a.first_name, a.last_name HAVING COUNT(fa.film_id) > (SELECT AVG(actor_films) FROM (SELECT COUNT(film_id) AS actor_films FROM film_actor GROUP BY actor_id) sub);",
    "ADV-04": "WITH ranked_films AS (SELECT c.name AS category_name, f.title, COUNT(r.rental_id) AS rental_count, DENSE_RANK() OVER (PARTITION BY c.category_id ORDER BY COUNT(r.rental_id) DESC) as rnk FROM category c JOIN film_category fc ON c.category_id = fc.category_id JOIN film f ON fc.film_id = f.film_id JOIN inventory i ON f.film_id = i.film_id JOIN rental r ON i.inventory_id = r.inventory_id GROUP BY c.category_id, c.name, f.film_id, f.title) SELECT category_name, title, rental_count, rnk FROM ranked_films WHERE rnk <= 3;",
    "ADV-05": "SELECT c.customer_id, c.first_name, c.last_name, SUM(p.amount) AS total_spending, RANK() OVER (ORDER BY SUM(p.amount) DESC) AS spending_rank FROM customer c JOIN payment p ON c.customer_id = p.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spending DESC;",
    "ADV-06": "SELECT c.customer_id, c.first_name, c.last_name FROM customer c JOIN rental r ON c.customer_id = r.customer_id JOIN inventory i ON r.inventory_id = i.inventory_id JOIN film_category fc ON i.film_id = fc.film_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING COUNT(DISTINCT fc.category_id) = (SELECT COUNT(*) FROM category);",
    "ADV-07": "SELECT TO_CHAR(payment_date, 'YYYY-MM') AS payment_month, SUM(amount) AS total_revenue FROM payment GROUP BY payment_month ORDER BY total_revenue DESC LIMIT 1;",
    "ADV-08": "WITH staff_revenue AS (SELECT s.store_id, st.staff_id, st.first_name, st.last_name, SUM(p.amount) AS revenue, ROW_NUMBER() OVER (PARTITION BY s.store_id ORDER BY SUM(p.amount) DESC) as rn FROM store s JOIN staff st ON s.store_id = st.store_id JOIN payment p ON st.staff_id = p.staff_id GROUP BY s.store_id, st.staff_id, st.first_name, st.last_name) SELECT store_id, staff_id, first_name, last_name, revenue FROM staff_revenue WHERE rn = 1;",
    "ADV-09": "SELECT f.film_id, f.title, COUNT(r.rental_id) AS rental_count FROM film f JOIN inventory i ON f.film_id = i.film_id JOIN rental r ON i.inventory_id = r.inventory_id GROUP BY f.film_id, f.title HAVING COUNT(r.rental_id) > (SELECT AVG(film_rentals) FROM (SELECT COUNT(r2.rental_id) AS film_rentals FROM film f2 LEFT JOIN inventory i2 ON f2.film_id = i2.film_id LEFT JOIN rental r2 ON i2.inventory_id = r2.inventory_id GROUP BY f2.film_id) sub);",
    "ADV-10": "SELECT DISTINCT c.customer_id, c.first_name, c.last_name FROM customer c JOIN rental r ON c.customer_id = r.customer_id JOIN inventory i ON r.inventory_id = i.inventory_id JOIN film_category fc ON i.film_id = fc.film_id GROUP BY c.customer_id, c.first_name, c.last_name, fc.category_id HAVING COUNT(r.rental_id) > 1;",

    "AI-01": "SELECT c.customer_id, c.first_name, c.last_name, SUM(p.amount) AS total_spent FROM customer c JOIN payment p ON c.customer_id = p.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spent DESC LIMIT 5;",
    "AI-02": "SELECT f.film_id, f.title, SUM(p.amount) AS revenue FROM film f JOIN inventory i ON f.film_id = i.film_id JOIN rental r ON i.inventory_id = r.inventory_id JOIN payment p ON r.rental_id = p.rental_id GROUP BY f.film_id, f.title ORDER BY revenue DESC LIMIT 10;",
    "AI-03": "SELECT c.name, COUNT(r.rental_id) AS rental_count FROM category c JOIN film_category fc ON c.category_id = fc.category_id JOIN inventory i ON fc.film_id = i.film_id JOIN rental r ON i.inventory_id = r.inventory_id GROUP BY c.category_id, c.name ORDER BY rental_count DESC LIMIT 1;",
    "AI-04": "SELECT c.customer_id, c.first_name, c.last_name, SUM(p.amount) AS total_spent FROM customer c JOIN payment p ON c.customer_id = p.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spent DESC LIMIT 1;",
    "AI-05": "SELECT c.customer_id, c.first_name, c.last_name FROM customer c LEFT JOIN rental r ON c.customer_id = r.customer_id WHERE r.rental_id IS NULL;",
    "AI-06": "SELECT a.actor_id, a.first_name, a.last_name, COUNT(fa.film_id) AS film_count FROM actor a JOIN film_actor fa ON a.actor_id = fa.actor_id GROUP BY a.actor_id, a.first_name, a.last_name ORDER BY film_count DESC LIMIT 10;",
    "AI-07": "WITH ranked_films AS (SELECT c.name AS category_name, f.title, COUNT(r.rental_id) AS rental_count, DENSE_RANK() OVER (PARTITION BY c.category_id ORDER BY COUNT(r.rental_id) DESC) as rnk FROM category c JOIN film_category fc ON c.category_id = fc.category_id JOIN film f ON fc.film_id = f.film_id JOIN inventory i ON f.film_id = i.film_id JOIN rental r ON i.inventory_id = r.inventory_id GROUP BY c.category_id, c.name, f.film_id, f.title) SELECT category_name, title, rental_count, rnk FROM ranked_films WHERE rnk <= 3;",
    "AI-08": "SELECT s.store_id, SUM(p.amount) AS total_revenue FROM payment p JOIN staff st ON p.staff_id = st.staff_id JOIN store s ON st.store_id = s.store_id GROUP BY s.store_id ORDER BY total_revenue DESC LIMIT 1;",
    "AI-09": "SELECT TO_CHAR(payment_date, 'YYYY-MM') AS month_name, SUM(amount) AS revenue FROM payment WHERE payment_date >= '2005-01-01' AND payment_date < '2006-01-01' GROUP BY month_name ORDER BY month_name;",
    "AI-10": "SELECT c.customer_id, c.first_name, c.last_name, SUM(p.amount) AS total_spent FROM customer c JOIN payment p ON c.customer_id = p.customer_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING SUM(p.amount) > (SELECT AVG(cust_spending) FROM (SELECT SUM(amount) AS cust_spending FROM payment GROUP BY customer_id) sub);",
}

conn = get_connection("sakila")
cur = conn.cursor()

print(f"Total golden queries to verify: {len(GOLDEN_QUERIES)}")
passed = 0
for qid, sql in GOLDEN_QUERIES.items():
    try:
        cur.execute(sql)
        res = cur.fetchall()
        passed += 1
        print(f"[{qid}] OK ({len(res)} rows returned)")
    except Exception as e:
        print(f"[{qid}] FAILED: {e}")

cur.close()
conn.close()
print(f"Golden Queries Verification: {passed}/{len(GOLDEN_QUERIES)} passed.")
