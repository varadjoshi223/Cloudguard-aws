from flask import Flask, jsonify, request
import os
import time
import json

# Initialize Flask
app = Flask(__name__)

# Sample product data
products = [
    {"id": 1, "name": "Laptop", "price": 55000},
    {"id": 2, "name": "Keyboard", "price": 1500},
    {"id": 3, "name": "Mouse", "price": 800},
    {"id": 4, "name": "Monitor", "price": 15000}
]


# Homepage
@app.route("/")
def home():
    return jsonify({
        "application": "CloudGuard Demo Store",
        "status": "Running",
        "version": "1.0"
    })


# Health check
@app.route("/health")
def health():
    return jsonify({
        "status": "healthy"
    }), 200


# Get all products
@app.route("/products")
def get_products():
    return jsonify(products)


# Place a demo order
@app.route("/order/<int:product_id>", methods=["POST"])
def place_order(product_id):

    for product in products:

        if product["id"] == product_id:

            return jsonify({
                "message": "Order placed successfully",
                "product": product["name"],
                "price": product["price"]
            }), 201

    return jsonify({
        "error": "Product not found"
    }), 404


# Simulate application failure
@app.route("/simulate/error", methods=["POST"])
def simulate_error():

    if os.getenv("ENABLE_SIMULATION") != "true":
        return jsonify({"error": "Simulation disabled"}), 403

    return jsonify({
        "error": "Application failure"
    }), 500


# Simulate CPU load for 5 seconds
@app.route("/simulate/cpu", methods=["POST"])
def simulate_cpu():

    if os.getenv("ENABLE_SIMULATION") != "true":
        return jsonify({"error": "Simulation disabled"}), 403

    end_time = time.time() + 5

    while time.time() < end_time:
        sum(i * i for i in range(5000))

    return jsonify({
        "message": "CPU test completed"
    })


# Generate JSON logs for monitoring
@app.after_request
def log_request(response):

    log = {
        "service": "cloudguard-store",
        "method": request.method,
        "path": request.path,
        "status_code": response.status_code,
        "timestamp": time.time()
    }

    print(json.dumps(log), flush=True)

    return response


# Start application
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)