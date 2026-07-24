import { useEffect, useMemo, useRef, useState } from "react";
import { Routes, Route, Link } from "react-router-dom";
import VendorDashboard from "./VendorDashboard";

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api/v1";
const quickReplies = ["Browse menu", "Popular items", "My cart"];

function BotIcon() {
  return <div className="bot-icon" aria-hidden="true">SF</div>;
}

function MenuCard({ item, onAdd }) {
  return (
    <article className="menu-card">
      <div className="food-emoji">{item.category?.toLowerCase().includes("drink") ? "🥤" : "🍽️"}</div>
      <div className="menu-info">
        <h3>{item.item_name}</h3>
        <p>{item.stall_name}</p>
        <span className="tag">{item.category}</span>
      </div>
      <div className="item-action">
        <strong>₹{Number(item.price).toFixed(0)}</strong>
        <button onClick={() => onAdd(item)}>Add</button>
      </div>
    </article>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Chatbot />} />
      <Route path="/vendor/*" element={<VendorDashboard />} />
    </Routes>
  );
}

function Chatbot() {
  const [messages, setMessages] = useState([
    { id: 1, from: "bot", type: "text", text: "Hi! I’m SmartFood AI 👋\nWhat would you like to eat today?" },
    { id: 2, from: "bot", type: "text", text: "Search dishes, explore stalls, and add items to your cart — just like WhatsApp." },
  ]);
  const [items, setItems] = useState([]);
  const [cart, setCart] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const chatEnd = useRef(null);

  useEffect(() => chatEnd.current?.scrollIntoView({ behavior: "smooth" }), [messages, loading]);

  const cartCount = cart.reduce((total, entry) => total + entry.quantity, 0);
  const cartTotal = cart.reduce((total, entry) => total + Number(entry.item.price) * entry.quantity, 0);

  const addToCart = (item) => {
    setCart((current) => {
      const found = current.find((entry) => entry.item.id === item.id);
      return found
        ? current.map((entry) => entry.item.id === item.id ? { ...entry, quantity: entry.quantity + 1 } : entry)
        : [...current, { item, quantity: 1 }];
    });
    setMessages((current) => [...current, { id: Date.now(), from: "bot", type: "text", text: `${item.item_name} added to your cart ✅` }]);
  };

  const showMenu = async (query = "") => {
    setLoading(true);
    setError("");
    try {
      const params = query ? `?search=${encodeURIComponent(query)}` : "";
      const response = await fetch(`${API_URL}/menu${params}`);
      if (!response.ok) throw new Error("Could not load the menu.");
      const data = await response.json();
      const results = data.slice(0, 8);
      setItems(results);
      setMessages((current) => [...current, {
        id: Date.now(), from: "bot", type: "menu",
        text: results.length ? `Here are ${results.length} menu choices${query ? ` for “${query}”` : ""}:` : "I couldn’t find that dish. Try biryani, pizza, burger, or shake."
      }]);
    } catch (requestError) {
      setError("Unable to reach the backend. Make sure it is running on port 8000.");
    } finally {
      setLoading(false);
    }
  };

  const sendMessage = async (value = input) => {
    const query = value.trim();
    if (!query) return;
    setMessages((current) => [...current, { id: Date.now(), from: "user", type: "text", text: query }]);
    setInput("");
    const lower = query.toLowerCase();
    if (lower.includes("cart")) {
      setMessages((current) => [...current, { id: Date.now() + 1, from: "bot", type: "text", text: cartCount ? `You have ${cartCount} item${cartCount === 1 ? "" : "s"} in your cart (₹${cartTotal.toFixed(0)}).` : "Your cart is empty. Let’s find something delicious!" }]);
      return;
    }
    if (lower === "browse menu" || lower === "popular items") return showMenu("");
    return showMenu(query.replace(/^(show|find|search|i want|give me)\s+/i, ""));
  };

  const menuMessage = useMemo(() => messages.findLast((message) => message.type === "menu")?.id, [messages]);

  return (
    <main className="app-shell">
      <section className="phone" aria-label="SmartFood AI chat">
        <header className="chat-header">
          <button className="back" aria-label="Back">‹</button>
          <BotIcon />
          <div className="chat-title"><h1>SmartFood AI</h1><span>● online</span></div>
          <Link to="/vendor" className="more" aria-label="Vendor Portal" style={{textDecoration: 'none', color: '#fff', fontSize: '12px', background: 'rgba(255,255,255,0.2)', padding: '4px 8px', borderRadius: '4px'}}>Vendor</Link>
        </header>
        <div className="encryption">🔒 Messages are secured with end-to-end encryption</div>
        <section className="chat-area">
          <div className="date">TODAY</div>
          {messages.map((message) => (
            <div className={`message-row ${message.from}`} key={message.id}>
              {message.from === "bot" && <BotIcon />}
              <div className={`bubble ${message.from}`}>
                <span>{message.text}</span><small> {new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}{message.from === "user" && " ✓✓"}</small>
              </div>
              {message.type === "menu" && message.id === menuMessage && items.length > 0 && <div className="cards">{items.map((item) => <MenuCard item={item} onAdd={addToCart} key={item.id} />)}</div>}
            </div>
          ))}
          {loading && <div className="message-row bot"><BotIcon /><div className="bubble bot typing"><i></i><i></i><i></i></div></div>}
          {error && <p className="error">{error}</p>}
          <div ref={chatEnd} />
        </section>
        <div className="quick-replies">{quickReplies.map((reply) => <button key={reply} onClick={() => sendMessage(reply)}>{reply}</button>)}</div>
        <form className="composer" onSubmit={(event) => { event.preventDefault(); sendMessage(); }}>
          <button type="button" aria-label="Attach file">＋</button>
          <input value={input} onChange={(event) => setInput(event.target.value)} placeholder="Message SmartFood AI" aria-label="Message" />
          <button className="send" type="submit" aria-label="Send message">➤</button>
        </form>
      </section>
      <aside className="cart-panel">
        <div className="cart-heading"><div><p>YOUR ORDER</p><h2>Cart ({cartCount})</h2></div><span>🛍️</span></div>
        {cart.length === 0 ? <div className="empty-cart"><span>🍱</span><p>Your cart is waiting for something tasty.</p></div> : <>{cart.map(({ item, quantity }) => <div className="cart-item" key={item.id}><span>{quantity}×</span><p>{item.item_name}<small>{item.stall_name}</small></p><strong>₹{(Number(item.price) * quantity).toFixed(0)}</strong></div>)}<div className="total"><span>Total</span><strong>₹{cartTotal.toFixed(0)}</strong></div><button className="checkout">Continue to checkout</button></>}
      </aside>
    </main>
  );
}
