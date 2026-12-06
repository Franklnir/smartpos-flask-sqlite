document.addEventListener('DOMContentLoaded', () => {
  const buttons = document.querySelectorAll('.product-choice');
  const list = document.querySelector('#cart-items');
  const totalEl = document.querySelector('#cart-total');
  const subtotalEl = document.querySelector('#cart-subtotal');
  const discountTotalEl = document.querySelector('#cart-discount');
  const discountEl = document.querySelector('#discount');
  const hintEl = document.querySelector('#discount-hint');
  const dataEl = document.querySelector('#cart-data');
  const form = document.querySelector('#checkout-form');

  if (!buttons.length || !list || !totalEl || !dataEl || !form) return;

  const cart = {};
  const money = (n) => 'Rp' + Number(n).toLocaleString('id-ID');

  function addToCart(id, stock) {
    if (!cart[id]) {
      const button = document.querySelector(`.product-choice[data-id="${id}"]`);
      if (!button) return;
      cart[id] = {
        id,
        name: button.dataset.name,
        price: Number(button.dataset.price),
        qty: 0,
        stock: Number(stock ?? button.dataset.stock),
      };
    }
    if (cart[id].qty < cart[id].stock) cart[id].qty++;
    draw();
  }

  function draw() {
    list.innerHTML = '';
    let subtotal = 0;

    Object.values(cart).forEach((item) => {
      subtotal += item.price * item.qty;
      const row = document.createElement('div');
      row.className = 'cart-line d-flex justify-content-between align-items-center gap-2';
      row.innerHTML = `<span class="flex-grow-1">${item.name}<small class="d-block text-muted">${money(item.price)} × ${item.qty}</small></span>
        <span class="btn-group btn-group-sm" role="group">
          <button type="button" class="btn btn-outline-secondary" data-minus="${item.id}" aria-label="Kurangi ${item.name}">−</button>
          <button type="button" class="btn btn-outline-secondary" data-plus="${item.id}" aria-label="Tambah ${item.name}">+</button>
        </span>
        <button type="button" class="btn btn-sm btn-outline-danger" data-remove="${item.id}" aria-label="Hapus ${item.name}">×</button>`;
      list.append(row);
    });

    if (!Object.keys(cart).length) {
      list.innerHTML = '<p class="text-muted">Belum ada produk.</p>';
    }

    if (discountEl) discountEl.max = String(subtotal);
    if (hintEl) hintEl.textContent = `Diskon maksimal ${money(subtotal)}`;

    const requestedDiscount = Math.max(0, Math.floor(Number(discountEl && discountEl.value) || 0));
    const discount = Math.min(requestedDiscount, subtotal);

    if (subtotalEl) subtotalEl.textContent = money(subtotal);
    if (discountTotalEl) discountTotalEl.textContent = '-' + money(discount);
    totalEl.textContent = money(subtotal - discount);
    dataEl.value = Object.values(cart)
      .map((item) => `${item.id}:${item.qty}`)
      .join(',');
  }

  buttons.forEach((button) => {
    button.addEventListener('click', () => addToCart(button.dataset.id));
  });

  // Dukungan barcode: tekan Enter di kolom pencarian untuk menambahkan produk
  // yang kode atau namanya paling cocok.
  const searchInput = document.querySelector('#product-search');
  if (searchInput) {
    searchInput.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      const keyword = searchInput.value.trim().toLowerCase();
      if (!keyword) return;
      const match = [...buttons].find((button) =>
        button.dataset.name.toLowerCase().includes(keyword) ||
        (button.dataset.code || '').toLowerCase() === keyword
      );
      if (!match) {
        alert(`Produk "${searchInput.value}" tidak ditemukan.`);
        return;
      }
      addToCart(match.dataset.id);
      searchInput.value = '';
    });
  }

  list.addEventListener('click', (e) => {
    const removeBtn = e.target.closest('[data-remove]');
    if (removeBtn) {
      delete cart[removeBtn.dataset.remove];
      draw();
      return;
    }

    const plusBtn = e.target.closest('[data-plus]');
    if (plusBtn) {
      const item = cart[plusBtn.dataset.plus];
      if (item && item.qty < item.stock) item.qty++;
      draw();
      return;
    }

    const minusBtn = e.target.closest('[data-minus]');
    if (minusBtn) {
      const item = cart[minusBtn.dataset.minus];
      if (!item) return;
      item.qty--;
      if (item.qty <= 0) delete cart[item.id];
      draw();
    }
  });

  if (discountEl) discountEl.addEventListener('input', draw);

  form.addEventListener('submit', (e) => {
    if (!Object.keys(cart).length) {
      e.preventDefault();
      alert('Keranjang masih kosong.');
      return;
    }

    const subtotal = Object.values(cart).reduce((sum, item) => sum + item.price * item.qty, 0);
    const discount = Number(discountEl && discountEl.value) || 0;
    if (discount > subtotal) {
      e.preventDefault();
      alert('Diskon tidak boleh melebihi subtotal transaksi.');
    }
  });

  draw();
});
