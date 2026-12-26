import { useCallback, useEffect, useMemo, useState } from "react";
import { BrowserRouter, Routes, Route, useLocation } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import OrderBar from "./components/OrderBar";
import MenuPage from "./pages/MenuPage";
import CartPage from "./pages/CartPage";
import PaymentPage from "./pages/PaymentPage";
// The drink designer is unhooked (its route and sidebar link) and returns once the base supports custom drinks.
// import DesignerPage from "./pages/DesignerPage";
import CollectPage from "./pages/CollectPage";
import { fetchMenu } from "./api";
import { localName, readMenu, refreshCart, sameDrink } from "./menu";
import IdleProvider from "./IdleProvider";
import { LanguageContext, useT, useLanguage } from "./i18n";
import './App.css';

// after a failed menu load, try again this soon; while it works, refresh it this often so drinks
// that sold out through the phone app, or a shop that closed, show on the screen too
const RETRY_MS = 5000;
const REFRESH_MS = 30000;
// how long "Added …" shows on the order bar
const ADDED_MS = 2500;

function Layout({ cartItems, added, categories, children }) {
  const { pathname } = useLocation();
  // the order bar shows while browsing, not on the order review, payment or pickup screens
  const showBar = ['/', ...categories.map(({ path }) => `/${path}`)].includes(pathname) && cartItems.length > 0;
  return (
    <div className="app-layout">
      <Sidebar categories={categories} />
      <main className={`content-area ${showBar ? 'with-order-bar' : ''}`}>
        {children}
        {showBar && <OrderBar cartItems={cartItems} added={added} />}
      </main>
    </div>
  );
}

// a calm notice instead of a raw error while the kiosk can't reach the backend; it keeps retrying
function OfflineNotice({ onRetry }) {
  const t = useT();
  return (
    <div className="offline-notice" role="status">
      <span className="offline-dot" aria-hidden="true" />
      <div>
        <strong>{t('offline.title')}</strong>
        <span>{t('offline.text')}</span>
      </div>
      <button className="btn btn-ghost" onClick={onRetry}>{t('offline.retry')}</button>
    </div>
  );
}

function Routing({ cartItems, menu, shop, loading, addToCart, updateCartItem, removeFromCart, clearCart }) {
  const t = useT();
  const { lang } = useLanguage();
  const closed = shop && !shop.open ? { code: shop.closed_code, message: shop.closed_message } : null;
  const menuProps = { addToCart, loading, closed };
  return (
    <Routes>
      <Route path="/" element={
        <MenuPage title={t('nav.all')} subtitle={t('menu.allSub')} drinks={menu.items} {...menuProps} />
      } />
      {menu.categories.map((category) => (
        <Route key={category.path} path={`/${category.path}`} element={
          <MenuPage title={localName(category, lang)} drinks={category.items} {...menuProps} />
        } />
      ))}
      <Route path="/cart" element={
        <CartPage cartItems={cartItems} updateCartItem={updateCartItem} removeFromCart={removeFromCart} />
      } />
      <Route path="/collect" element={<CollectPage />} />
      <Route path="/payment/:orderId" element={<PaymentPage clearCart={clearCart} shop={shop} />} />
    </Routes>
  );
}

function App() {
  // keeps track of current cart; each line has a qty (see menu.js)
  const [cartItems, setCartItems] = useState([])
  const [menu, setMenu] = useState(null) // null until the menu first loads
  const [shop, setShop] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [reload, setReload] = useState(0)
  const [added, setAdded] = useState(null) // { name, at } for the order bar's "Added …"
  const [lang, setLang] = useState('en')
  const language = useMemo(() => ({ lang, setLang }), [lang]);

  // load the shop and its menu, and again every so often so sold-out drinks and closing show up
  useEffect(() => {
    let cancelled = false;
    fetchMenu()
      .then(({ shop: nextShop, menu: raw }) => {
        if (cancelled) return;
        const next = readMenu(raw);
        setShop(nextShop);
        setMenu(next);
        setCartItems((lines) => (lines.length ? refreshCart(lines, next.items) : lines));
        setLoadError(null);
      })
      .catch((err) => { if (!cancelled) setLoadError(err); });
    return () => { cancelled = true; };
  }, [reload]);

  // try again soon after a failure, now and then otherwise, and as soon as the network is back
  useEffect(() => {
    const timer = setTimeout(() => setReload((n) => n + 1), loadError ? RETRY_MS : REFRESH_MS);
    return () => clearTimeout(timer);
  }, [loadError, reload]);
  useEffect(() => {
    const online = () => setReload((n) => n + 1);
    window.addEventListener('online', online);
    return () => window.removeEventListener('online', online);
  }, []);

  useEffect(() => {
    if (!added) return undefined;
    const timer = setTimeout(() => setAdded(null), ADDED_MS);
    return () => clearTimeout(timer);
  }, [added]);

  // the same cup again just raises the quantity
  const addToCart = (drink, choices) => {
    const line = { drink, choices };
    setCartItems((items) => {
      const index = items.findIndex((item) => sameDrink(item, line));
      if (index === -1) return [...items, { ...line, qty: 1 }];
      return items.map((item, i) => (i === index ? { ...item, qty: (item.qty ?? 1) + 1 } : item));
    });
    setAdded({ name: localName(drink, lang), at: Date.now() });
  };
  const updateCartItem = (index, changes) => {
    setCartItems(cartItems.map((item, i) => (i === index ? { ...item, ...changes } : item)));
  }
  const removeFromCart = (index) => {
    setCartItems(cartItems.filter((_, i) => i !== index));
  }
  const clearCart = useCallback(() => setCartItems([]), []);
  // the next customer starts in English with an empty order
  const resetKiosk = useCallback(() => { setCartItems([]); setLang('en'); }, []);

  const shown = menu ?? { categories: [], items: [] };

  return (
    <LanguageContext.Provider value={language}>
      <BrowserRouter>
        <IdleProvider hasSession={cartItems.length > 0 || lang !== 'en'} onReset={resetKiosk}>
          <Layout cartItems={cartItems} added={added} categories={shown.categories}>
            {loadError && <OfflineNotice onRetry={() => setReload((n) => n + 1)} />}
            <Routing cartItems={cartItems} menu={shown} shop={shop} loading={menu === null && !loadError}
              addToCart={addToCart} updateCartItem={updateCartItem} removeFromCart={removeFromCart} clearCart={clearCart} />
          </Layout>
        </IdleProvider>
      </BrowserRouter>
    </LanguageContext.Provider>
  );
}

export default App;
