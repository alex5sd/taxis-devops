import os
import time
import random
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from prometheus_fastapi_instrumentator import Instrumentator

app = FastAPI(title="Taxi S API", version="1.1.0")

# Подключаем сбор метрик для Этапа 6 (Prometheus)
Instrumentator().instrument(app).expose(app)

# Настройки БД из переменных окружения
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "taxis")
DB_USER = os.getenv("DB_USER", "taxis_user")
DB_PASS = os.getenv("DB_PASS", "secret_pass")

memory_leak_storage = []

class RideRequest(BaseModel):
    passenger_name: str
    pickup_address: str
    destination_address: str

def get_db_connection():
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASS,
        connect_timeout=3
    )

@app.on_event("startup")
def init_db():
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rides (
                id SERIAL PRIMARY KEY,
                passenger_name VARCHAR(100),
                pickup_address VARCHAR(200),
                destination_address VARCHAR(200),
                price INT,
                status VARCHAR(50),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        cur.close()
        conn.close()
        print("База данных Taxi S успешно инициализирована!")
    except Exception as e:
        print(f"Внимание: БД пока недоступна при старте: {e}")

@app.get("/", response_class=HTMLResponse)
def read_root():
    """Главная веб-страница сервиса Taxi S"""
    return """
    <!DOCTYPE html>
    <html lang="ru">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Taxi S — Премиальный сервис поездок</title>
        <style>
            body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #121212; color: #f5f5f5; margin: 0; padding: 20px; }
            .container { max-width: 700px; margin: 0 auto; }
            header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #333; padding-bottom: 15px; margin-bottom: 25px; }
            h1 { margin: 0; color: #f5c518; letter-spacing: 1px; }
            .badge { background: #1e3a29; color: #4ade80; padding: 5px 12px; border-radius: 20px; font-size: 13px; }
            .card { background: #1e1e1e; padding: 20px; border-radius: 12px; margin-bottom: 25px; box-shadow: 0 4px 15px rgba(0,0,0,0.4); }
            input { width: 100%; padding: 12px; margin: 8px 0 15px; border-radius: 8px; border: 1px solid #333; background: #2a2a2a; color: #fff; box-sizing: border-box; font-size: 15px; }
            button { width: 100%; padding: 14px; background: #f5c518; color: #121212; border: none; border-radius: 8px; font-size: 16px; font-weight: bold; cursor: pointer; transition: 0.2s; }
            button:hover { background: #e0b312; }
            .ride-item { background: #252525; padding: 15px; border-radius: 8px; margin-bottom: 10px; border-left: 4px solid #f5c518; display: flex; justify-content: space-between; align-items: center; }
            .price { font-size: 18px; font-weight: bold; color: #f5c518; }
            .status { font-size: 12px; background: #333; padding: 4px 8px; border-radius: 4px; color: #ccc; }
        </style>
    </head>
    <body>
        <div class="container">
            <header>
                <h1>TAXI S</h1>
                <span class="badge" id="db-status">Проверка БД...</span>
            </header>

            <div class="card">
                <h3 style="margin-top:0;">Заказать поездку</h3>
                <input type="text" id="passenger" placeholder="Ваше имя (например, Дмитрий)" required>
                <input type="text" id="pickup" placeholder="Откуда (например, Большая Садовая, 45)" required>
                <input type="text" id="dest" placeholder="Куда (например, Аэропорт Платов)" required>
                <button onclick="orderTaxi()">Вызвать Taxi S</button>
            </div>

            <h3>Активные и недавние заказы</h3>
            <div id="rides-list">Загрузка заказов...</div>
        </div>

        <script>
            async function checkHealth() {
                const badge = document.getElementById('db-status');
                try {
                    const res = await fetch('/health');
                    if (res.ok) {
                        badge.textContent = '● Система и БД онлайн';
                        badge.style.background = '#1e3a29';
                        badge.style.color = '#4ade80';
                    } else { throw new Error(); }
                } catch {
                    badge.textContent = '● Ошибка подключения к БД';
                    badge.style.background = '#3a1e1e';
                    badge.style.color = '#f87171';
                }
            }

            async function loadRides() {
                const list = document.getElementById('rides-list');
                try {
                    const res = await fetch('/rides');
                    const data = await res.json();
                    if (!data.rides || data.rides.length === 0) {
                        list.innerHTML = '<p style="color:#888;">Заказов пока нет. Станьте первым пассажиром!</p>';
                        return;
                    }
                    list.innerHTML = data.rides.map(r => `
                        <div class="ride-item">
                            <div>
                                <strong>${r.passenger_name}</strong><br>
                                <span style="color:#aaa; font-size:14px;">${r.pickup_address} &rarr; ${r.destination_address}</span>
                            </div>
                            <div style="text-align:right;">
                                <div class="price">${r.price} ₽</div>
                                <span class="status">${r.status}</span>
                            </div>
                        </div>
                    `).join('');
                } catch (e) {
                    list.innerHTML = '<p style="color:#f87171;">Не удалось загрузить список поездок.</p>';
                }
            }

            async function orderTaxi() {
                const passenger_name = document.getElementById('passenger').value;
                const pickup_address = document.getElementById('pickup').value;
                const destination_address = document.getElementById('dest').value;
                if (!passenger_name || !pickup_address || !destination_address) {
                    alert('Пожалуйста, заполните все поля!');
                    return;
                }
                const res = await fetch('/rides', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ passenger_name, pickup_address, destination_address })
                });
                if (res.ok) {
                    document.getElementById('pickup').value = '';
                    document.getElementById('dest').value = '';
                    loadRides();
                } else {
                    alert('Ошибка при создании заказа!');
                }
            }

            checkHealth();
            loadRides();
            setInterval(loadRides, 5000);
        </script>
    </body>
    </html>
    """

@app.get("/health")
def health_check():
    try:
        conn = get_db_connection()
        conn.close()
        return {"service": "Taxi S", "status": "healthy", "database": "connected"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Database unreachable: {str(e)}")

@app.post("/rides")
def create_ride(ride: RideRequest):
    _ = [x ** 2 for x in range(150000)]
    price = random.randint(250, 1500)

    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            INSERT INTO rides (passenger_name, pickup_address, destination_address, price, status)
            VALUES (%s, %s, %s, %s, %s) RETURNING *;
            """,
            (ride.passenger_name, ride.pickup_address, ride.destination_address, price, "SEARCHING_DRIVER")
        )
        new_ride = cur.fetchone()
        conn.commit()
        cur.close()
        conn.close()
        return {"service": "Taxi S", "message": "Заказ создан, ищем машину!", "ride": new_ride}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка БД: {str(e)}")

@app.get("/rides")
def get_rides():
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM rides ORDER BY id DESC LIMIT 10;")
        rides = cur.fetchall()
        cur.close()
        conn.close()
        return {"service": "Taxi S", "rides": rides}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка БД: {str(e)}")

# --- СПЕЦИАЛЬНЫЕ ЭНДПОИНТЫ ДЛЯ ЭТАПА 7 (ТРАБЛШУТИНГ) ---

@app.get("/debug/leak")
def trigger_memory_leak():
    memory_leak_storage.append("X" * (50 * 1024 * 1024))
    return {"status": "Leaked 50MB", "total_blocks": len(memory_leak_storage)}

@app.get("/debug/slow")
def trigger_slow_response():
    time.sleep(5)
    return {"status": "Sorry for the delay!"}
