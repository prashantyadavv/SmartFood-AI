import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { LogOut, Package, Clock, CheckCircle, ChefHat, RefreshCw, ChevronLeft } from "lucide-react";

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api/v1";

export default function VendorDashboard() {
  const [token, setToken] = useState(localStorage.getItem("vendorToken") || "");
  const [vendors, setVendors] = useState([]);
  const [activeVendor, setActiveVendor] = useState(null);
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [loginForm, setLoginForm] = useState({ registration_number: "", password: "" });

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API_URL}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(loginForm),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Login failed");
      
      setToken(data.access_token);
      localStorage.setItem("vendorToken", data.access_token);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    setToken("");
    localStorage.removeItem("vendorToken");
    setVendors([]);
    setActiveVendor(null);
    setOrders([]);
  };

  const fetchVendors = async () => {
    try {
      const res = await fetch(`${API_URL}/vendors/me`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.status === 401) { handleLogout(); return; }
      const data = await res.json();
      setVendors(data);
      if (data.length > 0) setActiveVendor(data[0]);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchOrders = async () => {
    if (!activeVendor) return;
    setLoading(true);
    try {
      const res = await fetch(`${API_URL}/orders/vendor/current`, {
        headers: { 
          Authorization: `Bearer ${token}`,
          "X-Vendor-ID": activeVendor.id.toString()
        },
      });
      if (res.ok) {
        const data = await res.json();
        setOrders(data);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (token) fetchVendors();
  }, [token]);

  useEffect(() => {
    fetchOrders();
    const interval = setInterval(fetchOrders, 10000); // poll every 10s
    return () => clearInterval(interval);
  }, [activeVendor]);

  const updateOrderStatus = async (orderId, newStatus) => {
    try {
      const res = await fetch(`${API_URL}/orders/${orderId}`, {
        method: "PUT",
        headers: { 
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
          "X-Vendor-ID": activeVendor.id.toString()
        },
        body: JSON.stringify({ status: newStatus }),
      });
      if (res.ok) fetchOrders();
      else {
        const data = await res.json();
        alert("Error: " + data.detail);
      }
    } catch (err) {
      console.error(err);
    }
  };

  if (!token) {
    return (
      <div className="vendor-auth-container">
        <Link to="/" className="vendor-back-link"><ChevronLeft size={16}/> Back to Chatbot</Link>
        <div className="vendor-glass-card login-card">
          <div className="vendor-logo"><ChefHat size={32}/> SmartFood Vendor</div>
          <h2>Sign In to Dashboard</h2>
          {error && <div className="vendor-error">{error}</div>}
          <form onSubmit={handleLogin}>
            <div className="vendor-input-group">
              <label>Registration Number</label>
              <input 
                type="text" 
                required 
                placeholder="e.g. 22CS1042"
                value={loginForm.registration_number} 
                onChange={(e) => setLoginForm({...loginForm, registration_number: e.target.value})} 
              />
            </div>
            <div className="vendor-input-group">
              <label>Password</label>
              <input 
                type="password" 
                required 
                placeholder="••••••••"
                value={loginForm.password} 
                onChange={(e) => setLoginForm({...loginForm, password: e.target.value})} 
              />
            </div>
            <button type="submit" disabled={loading} className="vendor-btn-primary">
              {loading ? "Authenticating..." : "Sign In"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  if (vendors.length === 0) {
    return (
      <div className="vendor-auth-container">
        <div className="vendor-glass-card">
          <h2>No Stalls Found</h2>
          <p>Your account is not linked to any vendor stalls.</p>
          <button onClick={handleLogout} className="vendor-btn-secondary">Sign Out</button>
        </div>
      </div>
    );
  }

  const statusColors = {
    pending: "status-orange",
    confirmed: "status-blue",
    preparing: "status-yellow",
    ready: "status-green"
  };

  return (
    <div className="vendor-dashboard">
      <nav className="vendor-nav">
        <div className="vendor-nav-brand">
          <ChefHat />
          <span>Vendor Portal</span>
        </div>
        <div className="vendor-nav-controls">
          <select 
            className="vendor-select"
            value={activeVendor?.id} 
            onChange={(e) => setActiveVendor(vendors.find(v => v.id === parseInt(e.target.value)))}
          >
            {vendors.map(v => <option key={v.id} value={v.id}>{v.stall_name}</option>)}
          </select>
          <button onClick={handleLogout} className="vendor-btn-logout"><LogOut size={16}/> Logout</button>
        </div>
      </nav>

      <main className="vendor-main">
        <header className="vendor-header">
          <div>
            <h1>Active Orders</h1>
            <p>Manage real-time orders for {activeVendor?.stall_name}</p>
          </div>
          <button onClick={fetchOrders} className="vendor-btn-icon"><RefreshCw size={18}/></button>
        </header>

        <div className="vendor-stats-grid">
          <div className="vendor-stat-card">
            <div className="stat-icon"><Package /></div>
            <div>
              <h3>Total Active</h3>
              <p>{orders.length} orders</p>
            </div>
          </div>
          <div className="vendor-stat-card">
            <div className="stat-icon orange"><Clock /></div>
            <div>
              <h3>Pending / Confirmed</h3>
              <p>{orders.filter(o => o.status === 'pending' || o.status === 'confirmed').length} orders</p>
            </div>
          </div>
          <div className="vendor-stat-card">
            <div className="stat-icon green"><CheckCircle /></div>
            <div>
              <h3>Ready for Pickup</h3>
              <p>{orders.filter(o => o.status === 'ready').length} orders</p>
            </div>
          </div>
        </div>

        <div className="vendor-orders-grid">
          {orders.length === 0 ? (
            <div className="vendor-empty-state">
              <Package size={48} opacity={0.2} />
              <p>No active orders at the moment.</p>
            </div>
          ) : (
            orders.map(order => (
              <div key={order.id} className="vendor-order-card">
                <div className="order-card-header">
                  <span className="order-number">#{order.order_number}</span>
                  <span className={`order-status ${statusColors[order.status] || ''}`}>{order.status.toUpperCase()}</span>
                </div>
                <div className="order-time">
                  Pickup: {new Date(order.pickup_time).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}
                </div>
                
                <div className="order-items-list">
                  {order.items.map(item => (
                    item.menu_item.vendor_id === activeVendor.id && (
                      <div key={item.id} className="order-item-row">
                        <span className="qty">{item.quantity}x</span>
                        <span className="name">{item.menu_item.item_name}</span>
                      </div>
                    )
                  ))}
                </div>
                
                {order.special_instructions && (
                  <div className="order-notes">
                    <strong>Note:</strong> {order.special_instructions}
                  </div>
                )}

                <div className="order-actions">
                  {order.status === 'pending' && (
                    <button onClick={() => updateOrderStatus(order.id, 'confirmed')} className="action-btn blue">Accept Order</button>
                  )}
                  {order.status === 'confirmed' && (
                    <button onClick={() => updateOrderStatus(order.id, 'preparing')} className="action-btn yellow">Start Preparing</button>
                  )}
                  {order.status === 'preparing' && (
                    <button onClick={() => updateOrderStatus(order.id, 'ready')} className="action-btn green">Mark as Ready</button>
                  )}
                  {order.status === 'ready' && (
                    <button onClick={() => updateOrderStatus(order.id, 'completed')} className="action-btn outline">Handed Over</button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </main>
    </div>
  );
}
