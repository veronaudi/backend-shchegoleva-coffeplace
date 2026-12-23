const API_BASE =
  window.location.port === "8080"
    ? ""                                   // через Nginx (8080) — запросы идут на тот же origin
    : window.location.port === "5173"
      ? "http://localhost:8080"            // локальный http.server на 5173 — идём через Nginx
      : "http://localhost:8000";           // всё остальное

const params = new URLSearchParams(window.location.search);
const itemId = params.get("id");

const messageEl = document.getElementById("message");
const itemInfoEl = document.getElementById("item-info");
const ordersListEl = document.getElementById("orders-list");

function toBase64(str) {
  return btoa(unescape(encodeURIComponent(str)));
}

function showMessage(text, isError = true) {
  messageEl.textContent = text;
  messageEl.className = "message " + (isError ? "error" : "ok");
}

function clearMessage() {
  messageEl.className = "message";
  messageEl.textContent = "";
}

async function loadItem() {
  if (!itemId) {
    showMessage("Не указан id позиции");
    return;
  }
  try {
    const res = await fetch(API_BASE + "/api/items/" + itemId);
    if (res.status === 404) {
      showMessage("Позиция не найдена");
      return;
    }
    if (!res.ok) {
      showMessage("Ошибка загрузки: " + res.status);
      return;
    }
    const item = await res.json();
    renderItem(item);
  } catch (e) {
    showMessage("Сервер недоступен");
  }
}

function renderItem(item) {
  itemInfoEl.textContent = "";
  const h2 = document.createElement("h2");
  h2.textContent = item.name;
  const pPrice = document.createElement("p");
  pPrice.textContent = "Цена: " + item.price + " ₽";
  const pStock = document.createElement("p");
  pStock.textContent = item.is_available ? "В наличии: " + item.stock : "Нет в наличии";
  const pDesc = document.createElement("p");
  pDesc.textContent = item.description || "—";

  itemInfoEl.appendChild(h2);
  itemInfoEl.appendChild(pPrice);
  itemInfoEl.appendChild(pStock);
  itemInfoEl.appendChild(pDesc);

  document.getElementById("edit-name").value = item.name || "";
  document.getElementById("edit-price").value = item.price || "";
  document.getElementById("edit-stock").value = item.stock ?? "";
  document.getElementById("edit-description").value = item.description || "";
}

async function loadOrders() {
  if (!itemId) return;
  try {
    const res = await fetch(API_BASE + "/api/items/" + itemId + "/orders");
    if (!res.ok) return;
    const orders = await res.json();
    renderOrders(orders);
  } catch (e) {
    showMessage("Сервер недоступен");
  }
}

function renderOrders(orders) {
  ordersListEl.textContent = "";
  if (!orders.length) {
    const p = document.createElement("p");
    p.textContent = "Заказов пока нет.";
    ordersListEl.appendChild(p);
    return;
  }
  orders.forEach(o => {
    const row = document.createElement("div");
    row.className = "cart-item";
    const text = document.createElement("div");
    text.textContent = `#${o.id} — ${o.client}, ${o.quantity} шт, ${o.created_at}`;
    row.appendChild(text);
    ordersListEl.appendChild(row);
  });
}

document.getElementById("order-submit").onclick = async () => {
  clearMessage();
  const client = document.getElementById("order-client").value.trim();
  const quantity = parseInt(document.getElementById("order-quantity").value || "1", 10);
  if (!client) {
    showMessage("Введите имя клиента");
    return;
  }
  if (!quantity || quantity <= 0) {
    showMessage("Количество должно быть больше 0");
    return;
  }
  try {
    const res = await fetch(API_BASE + `/api/items/${itemId}/orders`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client, quantity })
    });
    if (res.status === 201) {
      showMessage("Заказ добавлен", false);
      document.getElementById("order-client").value = "";
      loadItem();
      loadOrders();
    } else if (res.status === 409) {
      showMessage("Позиция отсутствует в наличии или недостаточно остатка");
    } else if (res.status === 401) {
      showMessage("Нужно войти (Basic Auth)");
    } else if (res.status === 404) {
      showMessage("Позиция не найдена");
    } else {
      showMessage("Ошибка: " + res.status);
    }
  } catch (e) {
    showMessage("Сервер недоступен");
  }
};

document.getElementById("edit-submit").onclick = async () => {
  clearMessage();
  const username = document.getElementById("auth-username").value.trim();
  const password = document.getElementById("auth-password").value;
  if (!username || !password) {
    showMessage("Введите логин и пароль для изменения");
    return;
  }
  const auth = "Basic " + toBase64(username + ":" + password);

  const body = {};
  const name = document.getElementById("edit-name").value.trim();
  const price = parseFloat(document.getElementById("edit-price").value);
  const stock = parseInt(document.getElementById("edit-stock").value || "", 10);
  const description = document.getElementById("edit-description").value.trim();

  if (name) body.name = name;
  if (price) body.price = price;
  if (!isNaN(stock)) body.stock = stock;
  if (description) body.description = description;

  const res = await fetch(API_BASE + "/api/items/" + itemId, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", "Authorization": auth },
    body: JSON.stringify(body)
  });

  if (res.status === 200) {
    showMessage("Позиция обновлена", false);
    loadItem();
  } else if (res.status === 401) {
    showMessage("Неверный логин или пароль");
  } else if (res.status === 403) {
    showMessage("Нельзя редактировать чужую запись");
  } else if (res.status === 404) {
    showMessage("Позиция не найдена");
  } else if (res.status === 400) {
    showMessage("Неверные данные (400)");
  } else {
    showMessage("Ошибка: " + res.status);
  }
};

loadItem();
loadOrders();