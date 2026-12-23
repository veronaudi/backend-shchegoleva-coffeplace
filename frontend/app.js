const API_BASE =
  window.location.port === "8080"
    ? ""                                   // через Nginx (8080) — запросы идут на тот же origin
    : window.location.port === "5173"
      ? "http://localhost:8080"            // локальный http.server на 5173 — идём через Nginx
      : "http://localhost:8000";           // всё остальное (например, файл или локальный uvicorn на 8000)

let authHeader = null;
let currentUsername = null;
let currentCategory = "";
let cart = JSON.parse(localStorage.getItem("cart") || "[]");

const cartPanel = document.getElementById("cart-panel");
const cartItemsEl = document.getElementById("cart-items");
const cartTotalEl = document.getElementById("cart-total");
const messageEl = document.getElementById("message");
const authStatusEl = document.getElementById("auth-status");
const loginPanel = document.getElementById("login-panel");
const createPanel = document.getElementById("create-panel");
const loginBtn = document.getElementById("open-login-btn");
const logoutBtn = document.getElementById("logout-btn");
const cardsEl = document.getElementById("cards");
const registerBtn = document.getElementById("open-register-btn");
const registerPanel = document.getElementById("register-panel");
const categoryNames = {
  coffee: "Кофе",
  sweet_bakery: "Выпечка сладкая",
  savory_bakery: "Выпечка сытная",
  non_coffee_drinks: "Напитки не кофе",
  ready_meals: "Готовые обеды",
  desserts: "Десерты"
};

function showMessage(text, isError = true) {
  messageEl.textContent = text;
  messageEl.className = "message " + (isError ? "error" : "ok");
}

function clearMessage() {
  messageEl.className = "message";
  messageEl.textContent = "";
}

function setAuth(username, password) {
  authHeader = "Basic " + btoa(username + ":" + password);
  currentUsername = username;
  authStatusEl.textContent = "Вы вошли как " + username;
  authStatusEl.classList.remove("hidden");
  createPanel.classList.remove("hidden");
  logoutBtn.classList.remove("hidden");
  loginBtn.classList.add("hidden");
  registerBtn.classList.add("hidden");
  loginPanel.classList.add("hidden");
  registerPanel.classList.add("hidden");
}

function clearAuth() {
  authHeader = null;
  currentUsername = null;
  authStatusEl.classList.add("hidden");
  createPanel.classList.add("hidden");
  logoutBtn.classList.add("hidden");
  loginBtn.classList.remove("hidden");
  registerBtn.classList.remove("hidden");
  loginPanel.classList.add("hidden");
  registerPanel.classList.add("hidden");
}

async function apiFetch(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (authHeader) headers["Authorization"] = authHeader;
  return fetch(API_BASE + path, Object.assign({}, options, { headers }));
}

registerBtn.onclick = () => {
  clearMessage();
  loginPanel.classList.add("hidden");
  registerPanel.classList.remove("hidden");
};

document.getElementById("register-cancel").onclick = () => {
  registerPanel.classList.add("hidden");
};

document.getElementById("register-submit").onclick = async () => {
  clearMessage();
  const username = document.getElementById("reg-username").value.trim();
  const password = document.getElementById("reg-password").value;
  if (!username || !password) {
    showMessage("Введите логин и пароль");
    return;
  }
  try {
    const res = await fetch(API_BASE + "/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password })
    });
    if (res.status === 201) {
      showMessage("Регистрация успешна, теперь войдите", false);
      registerPanel.classList.add("hidden");
      document.getElementById("reg-username").value = "";
      document.getElementById("reg-password").value = "";
    } else if (res.status === 409) {
      showMessage("Пользователь с таким логином уже существует");
    } else if (res.status === 400) {
      showMessage("Неверные данные (400)");
    } else {
      showMessage("Ошибка регистрации: " + res.status);
    }
  } catch (e) {
    showMessage("Сервер недоступен");
  }
};

async function loadItems() {
  try {
    const url = currentCategory
      ? `/api/items?category=${encodeURIComponent(currentCategory)}`
      : "/api/items";
    const res = await apiFetch(url);
    if (!res.ok) {
      showMessage("Ошибка загрузки списка: " + res.status);
      return;
    }
    const items = await res.json();
    renderCards(items);
  } catch (e) {
    showMessage("Сервер недоступен");
  }
}

function renderCards(items) {
  cardsEl.textContent = "";
  if (!items.length) {
    const empty = document.createElement("p");
    empty.textContent = "Пока нет позиций в меню.";
    empty.style.color = "#214156";
    cardsEl.appendChild(empty);
    return;
  }
  items.forEach(item => {
    const card = document.createElement("div");
    card.className = "food-card fade-in";

    const h3 = document.createElement("h3");
    h3.textContent = item.name; // безопасно (XSS)

    const desc = document.createElement("div");
    desc.className = "description";
    desc.textContent = item.description || "—";

    const meta = document.createElement("div");
    meta.className = "meta";

    const price = document.createElement("div");
    price.className = "price-tag";
    price.textContent = item.price + " ";
    const rub = document.createElement("span");
    rub.textContent = "₽";
    price.appendChild(rub);

    const categoryNames = {
      coffee: "Кофе",
      sweet_bakery: "Выпечка сладкая",
      savory_bakery: "Выпечка сытная",
      non_coffee_drinks: "Напитки не кофе",
      ready_meals: "Готовые обеды",
      desserts: "Десерты"
    };

    const cat = document.createElement("div");
    cat.className = "category-label";
    cat.textContent = categoryNames[item.category] || item.category;

    meta.appendChild(price);
    meta.appendChild(cat);

    const stock = document.createElement("div");
    stock.className = "stock-info";
    stock.textContent = item.is_available
      ? `В наличии: ${item.stock}`
      : "Нет в наличии";

    card.appendChild(h3);
    card.appendChild(desc);
    card.appendChild(meta);
    card.appendChild(stock);

    const actions = document.createElement("div");
    actions.style.display = "flex";
    actions.style.gap = "8px";
    actions.style.marginTop = "8px";

    const addBtn = document.createElement("button");
    addBtn.className = "add-to-cart-btn";
    addBtn.textContent = "+ В корзину";
    addBtn.onclick = () => addToCart(item);
    actions.appendChild(addBtn);

    const openBtn = document.createElement("a");
    openBtn.className = "btn btn-outline";
    openBtn.textContent = "Открыть";
    openBtn.href = `item.html?id=${item.id}`;
    actions.appendChild(openBtn);

    const delBtn = document.createElement("button");
    delBtn.className = "btn btn-danger";
    delBtn.textContent = "Удалить";
    delBtn.onclick = () => deleteItem(item.id);
    actions.appendChild(delBtn);

    card.appendChild(actions);

    cardsEl.appendChild(card);
  });
}

async function deleteItem(id) {
  clearMessage();
  const res = await apiFetch("/api/items/" + id, { method: "DELETE" });
  if (res.status === 204) {
    showMessage("Позиция удалена", false);
    loadItems();
  } else if (res.status === 401) {
    showMessage("Нужно войти, чтобы удалить запись");
  } else if (res.status === 403) {
    showMessage("Нельзя удалить чужую запись");
  } else if (res.status === 404) {
    showMessage("Запись уже удалена или не найдена");
  } else {
    showMessage("Ошибка удаления: " + res.status);
  }
}

async function createItem() {
  clearMessage();
  const name = document.getElementById("item-name").value.trim();
  const price = parseFloat(document.getElementById("item-price").value);
  const stock = parseInt(document.getElementById("item-stock").value || "0", 10);
  const category = document.getElementById("item-category").value.trim() || "coffee";
  const description = document.getElementById("item-description").value.trim();

  if (!name) {
    showMessage("Введите название позиции");
    return;
  }
  if (!price || price <= 0) {
    showMessage("Цена должна быть больше 0");
    return;
  }

  const res = await apiFetch("/api/items", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, price, stock, category, description })
  });

  if (res.status === 201) {
    showMessage("Позиция создана", false);
    document.getElementById("item-name").value = "";
    document.getElementById("item-price").value = "";
    document.getElementById("item-description").value = "";
    loadItems();
  } else if (res.status === 401) {
    showMessage("Нужно войти, чтобы создать запись");
  } else if (res.status === 400) {
    showMessage("Неверные данные (400)");
  } else {
    showMessage("Ошибка создания: " + res.status);
  }
}

loginBtn.onclick = () => {
  clearMessage();
  loginPanel.classList.remove("hidden");
};

document.getElementById("login-cancel").onclick = () => {
  loginPanel.classList.add("hidden");
};

document.getElementById("login-submit").onclick = async () => {
  clearMessage();
  const username = document.getElementById("username").value.trim();
  const password = document.getElementById("password").value;
  if (!username || !password) {
    showMessage("Введите логин и пароль");
    return;
  }
  try {
    const res = await fetch(API_BASE + "/auth/me", {
      headers: { "Authorization": "Basic " + btoa(username + ":" + password) }
    });
    if (res.status === 200) {
      setAuth(username, password);
      showMessage("Вход выполнен", false);
    } else {
      showMessage("Неверный логин или пароль");
    }
  } catch (e) {
    showMessage("Сервер недоступен");
  }
};

logoutBtn.onclick = () => {
  clearAuth();
  showMessage("Вы вышли", false);
};

document.getElementById("create-submit").onclick = createItem;

document.querySelectorAll(".category-chip").forEach(chip => {
  chip.onclick = () => {
    document.querySelectorAll(".category-chip").forEach(c => c.classList.remove("active"));
    chip.classList.add("active");
    currentCategory = chip.dataset.category;
    loadItems();
  };
});

function saveCart() {
  localStorage.setItem("cart", JSON.stringify(cart));
}

function renderCart() {
  cartItemsEl.textContent = "";
  if (!cart.length) {
    cartPanel.classList.add("hidden");
    return;
  }
  cartPanel.classList.remove("hidden");

  let total = 0;
  cart.forEach(entry => {
    total += entry.price * entry.quantity;

    const row = document.createElement("div");
    row.className = "cart-item";

    const name = document.createElement("div");
    name.className = "name";
    name.textContent = entry.name;

    const controls = document.createElement("div");
    controls.className = "qty-controls";

    const minus = document.createElement("button");
    minus.textContent = "−";
    minus.onclick = () => {
      entry.quantity -= 1;
      if (entry.quantity <= 0) {
        cart = cart.filter(c => c.id !== entry.id);
      }
      saveCart();
      renderCart();
    };

    const qty = document.createElement("span");
    qty.textContent = entry.quantity;

    const plus = document.createElement("button");
    plus.textContent = "+";
    plus.onclick = () => {
      entry.quantity += 1;
      saveCart();
      renderCart();
    };

    controls.appendChild(minus);
    controls.appendChild(qty);
    controls.appendChild(plus);

    const price = document.createElement("div");
    price.className = "price-tag";
    price.textContent = (entry.price * entry.quantity) + " ";

    row.appendChild(name);
    row.appendChild(controls);
    row.appendChild(price);
    cartItemsEl.appendChild(row);
  });

  cartTotalEl.textContent = "Итого: " + total + " ₽";
}

function addToCart(item) {
  if (!item.is_available || item.stock <= 0) {
    showMessage("Позиция отсутствует в наличии");
    return;
  }
  const existing = cart.find(c => c.id === item.id);
  if (existing) {
    existing.quantity += 1;
  } else {
    cart.push({
      id: item.id,
      name: item.name,
      price: item.price,
      quantity: 1
    });
  }
  saveCart();
  renderCart();
  showMessage(`«${item.name}» добавлено в корзину`, false);
}

async function checkout() {
  clearMessage();
  if (!authHeader) {
    showMessage("Чтобы оформить заказ, нужно войти");
    return;
  }
  if (!cart.length) {
    showMessage("Корзина пуста");
    return;
  }

  for (const entry of cart) {
    const res = await apiFetch(`/api/items/${entry.id}/orders`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client: currentUsername || "guest",
        quantity: entry.quantity
      })
    });
    if (res.status !== 201) {
      if (res.status === 401) {
        showMessage("Нужно войти, чтобы оформить заказ");
      } else if (res.status === 409) {
        showMessage(`Недостаточно остатка для «${entry.name}»`);
      } else if (res.status === 404) {
        showMessage(`Позиция «${entry.name}» не найдена`);
      } else {
        showMessage("Ошибка оформления: " + res.status);
      }
      return;
    }
  }

  cart = [];
  saveCart();
  renderCart();
  showMessage("Заказ оформлен", false);
  loadItems();
}

document.getElementById("checkout-btn").onclick = checkout;
document.getElementById("clear-cart-btn").onclick = () => {
  cart = [];
  saveCart();
  renderCart();
  showMessage("Корзина очищена", false);
};

renderCart();

loadItems();