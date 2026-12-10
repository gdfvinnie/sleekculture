"use strict";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, ChevronLeft, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { Navbar } from "@/components/Navbar";
import { Footer } from "@/components/Footer";
import { useCart } from "@/context/CartContext";
import { useCountry } from "@/context/CountryContext";
import { useAuth } from "@/context/AuthContext";
import { useOrders } from "@/context/OrdersContext";
import { api } from "@/lib/api";
const PAYMENT_METHODS = [
  {
    value: "card",
    label: "Debit / Credit Card",
    description: "Visa, Mastercard and Verve. Pay now — no account needed.",
    online: true,
  },
  {
    value: "paystack",
    label: "Paystack",
    description:
      "Card, bank transfer, USSD and more on Paystack's secure payment page. No account needed.",
    online: true,
  },
  {
    value: "bank_transfer",
    label: "Bank Transfer",
    description:
      "Pay straight from your bank app. Account details are shown after you place the order.",
  },
  {
    value: "pay_on_delivery",
    label: "Pay on Delivery",
    description: "Pay cash when your order arrives at your door.",
  },
];

/* Paystack Inline is loaded on demand — shoppers who never reach the card step
   never download it. */
const PAYSTACK_SCRIPT = "https://js.paystack.co/v1/inline.js";
let paystackLoad = null;
function loadPaystack() {
  if (window.PaystackPop) return Promise.resolve(window.PaystackPop);
  if (paystackLoad) return paystackLoad;
  paystackLoad = new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${PAYSTACK_SCRIPT}"]`);
    const onLoad = () =>
      window.PaystackPop
        ? resolve(window.PaystackPop)
        : reject(new Error("Paystack failed to load."));
    if (existing) {
      existing.addEventListener("load", onLoad, { once: true });
      existing.addEventListener("error", () => reject(new Error("Paystack failed to load.")), {
        once: true,
      });
      return;
    }
    const script = document.createElement("script");
    script.src = PAYSTACK_SCRIPT;
    script.async = true;
    script.onload = onLoad;
    script.onerror = () => reject(new Error("Paystack failed to load."));
    document.head.appendChild(script);
  });
  return paystackLoad;
}

/* Where Paystack sends the customer back after its hosted page. */
function paymentReturnUrl() {
  const base = (import.meta.env.BASE_URL || "/").replace(/\/$/, "");
  return `${window.location.origin}${base}/#/payment/return`;
}

function newReference(orderId) {
  return `SC${orderId}-${Date.now().toString(36)}${Math.random()
    .toString(36)
    .slice(2, 6)}`.toUpperCase();
}
const inputClass =
  "w-full border border-border bg-transparent px-3 py-2.5 text-sm outline-none transition-colors placeholder:text-muted-foreground/60 focus:border-accent";
function Field({ label, error, children }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-semibold uppercase tracking-widest text-muted-foreground">
        {label}
      </span>
      {children}
      {error && <span className="mt-1 block text-xs text-destructive">{error}</span>}
    </label>
  );
}
export default function Checkout() {
  const { cart, cartTotal, clearCart } = useCart();
  const { formatPrice, country } = useCountry();
  const { user } = useAuth();
  const { placeOrder, verifyPayment } = useOrders();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    fullName: "",
    email: user?.email ?? "",
    phone: "",
    address: "",
    city: "",
    state: "",
    country: country?.name ?? "Nigeria",
    postalCode: "",
    notes: "",
  });
  const [paymentMethod, setPaymentMethod] = useState("card");
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [serverError, setServerError] = useState(null);
  /* Set when an on-page card attempt fails for a reason other than the
     customer closing the window — they can then finish on Paystack's own
     page for the same order, without creating a duplicate. */
  const [fallbackOrder, setFallbackOrder] = useState(null);
  /* Shipping comes from the store settings, so the banner, this summary and
     the server-side charge can never disagree. */
  const [config, setConfig] = useState(null);
  const threshold = config?.freeShippingThreshold ?? 150;
  const fee = config?.shippingFee ?? 25;
  const shippingFee = threshold > 0 && cartTotal >= threshold ? 0 : fee;
  const total = cartTotal + shippingFee;
  const cardAvailable = config ? config.paymentsConfigured : true;
  const methods = cardAvailable
    ? PAYMENT_METHODS
    : PAYMENT_METHODS.filter((m) => !m.online);
  useEffect(() => {
    api
      .storeConfig()
      .then((c) => {
        setConfig(c);
        /* Card payments need a connected provider; default to the method
           that can actually be fulfilled. */
        if (!c.paymentsConfigured) {
          setPaymentMethod((current) =>
            current === "card" || current === "paystack" ? "bank_transfer" : current
          );
        }
      })
      .catch(() => {
      });
  }, []);
  // If the customer session resolves after mount, prefill the email.
  useEffect(() => {
    if (user?.email) {
      setForm((f) => (f.email ? f : { ...f, email: user.email }));
    }
  }, [user]);
  // The delivery country follows the country selector, so the address that
  // reaches the server always matches the currency the customer was quoted in.
  useEffect(() => {
    setForm((f) =>
      f.country === country.name ? f : { ...f, country: country.name }
    );
  }, [country.name]);
  const setField = (key, value) => setForm((f) => ({ ...f, [key]: value }));
  /* Continue an existing order on Paystack's hosted page. */
  const payOnHostedPage = async (order) => {
    setSubmitting(true);
    setServerError(null);
    try {
      const init = await api.initializePayment(order.id, paymentReturnUrl());
      if (!init?.authorizationUrl) {
        throw new Error(init?.error || "Payment could not be started. Please try again.");
      }
      sessionStorage.setItem(
        "sc-pending-payment",
        JSON.stringify({ orderId: order.id, reference: init.reference })
      );
      window.location.href = init.authorizationUrl;
    } catch (err) {
      setServerError(err?.message || "Payment could not be started.");
      setSubmitting(false);
    }
  };

  const finishOrder = (order) => {
    clearCart();
    toast({
      title: "ORDER CONFIRMED",
      description: `${order.orderNumber} — thank you for shopping sleekculture.`,
    });
    navigate(`/order-confirmation/${order.id}`, { state: { order } });
  };
  const submit = async (e) => {
    e.preventDefault();
    setServerError(null);
    setFieldErrors({});
    setSubmitting(true);
    try {
      const result = await placeOrder({
        items: cart.map((i) => ({
          productId: i.productId,
          name: i.name,
          size: i.size,
          color: i.color,
          quantity: i.quantity,
        })),
        shipping: form,
        paymentMethod,
        // Display currency at checkout. The server converts the USD total with
        // its own rates and stores the exact amount it will verify later.
        currency: country?.currency,
      });
      if (!result.ok) {
        setFieldErrors(result.fieldErrors ?? {});
        setServerError(result.error);
        toast({
          title: "CHECKOUT ERROR",
          description: result.error,
          variant: "destructive",
        });
        return;
      }
      const { order } = result;
      if (order.paymentStatus === "succeeded") {
        finishOrder(order);
        return;
      }

      /* Card: Paystack Inline, opened straight from this page. The amount and
         currency are the ones the backend computed and stored on the order,
         and the payment is only accepted after the backend verifies it with
         Paystack's API. */
      if (paymentMethod === "card") {
        const publicKey = config?.paystackPublicKey;
        const amount = order.chargeAmount;
        const chargeCurrency = order.chargeCurrency || "NGN";

        if (!publicKey || !amount) {
          // No public key configured: still take payment, via Paystack's
          // hosted page (initialised server-side).
          const init = await api.initializePayment(order.id, paymentReturnUrl());
          if (!init?.authorizationUrl) {
            throw new Error(init?.error || "Payment could not be started. Please try again.");
          }
          sessionStorage.setItem(
            "sc-pending-payment",
            JSON.stringify({ orderId: order.id, reference: init.reference })
          );
          window.location.href = init.authorizationUrl;
          return;
        }

        const reference = newReference(order.id);
        const PaystackPop = await loadPaystack();
        let paidReference = null;
        try {
          paidReference = await new Promise((resolve, reject) => {
            /* A popup that never opens (blocked script, misconfigured key)
               must not leave the button spinning forever. */
            const watchdog = setTimeout(
              () =>
                reject(
                  new Error(
                    "The card window didn't open. Please allow pop-ups for this site and try again, or pay on Paystack's page."
                  )
                ),
              45000
            );
            let handler;
            try {
              handler = PaystackPop.setup({
                key: publicKey,
                email: form.email,
                amount,
                currency: chargeCurrency,
                ref: reference,
                metadata: { orderId: order.id, orderNumber: order.orderNumber },
                callback: (response) => {
                  clearTimeout(watchdog);
                  resolve(response?.reference || reference);
                },
                onClose: () => {
                  clearTimeout(watchdog);
                  reject(
                    Object.assign(
                      new Error(
                        "The payment window was closed before the payment completed. Your order is saved — you can pay for it below."
                      ),
                      { code: "CLOSED" }
                    )
                  );
                },
              });
              handler.openIframe();
            } catch (err) {
              clearTimeout(watchdog);
              reject(err);
            }
          });
        } catch (err) {
          setFallbackOrder(order);
          throw err;
        }

        const verified = await verifyPayment(order.id, paidReference);
        if (verified?.verified) {
          finishOrder(verified.order ?? order);
          return;
        }
        setFallbackOrder(order);
        setServerError(
          verified?.error ||
            "We couldn't confirm your payment. Please try again or choose another method."
        );
        return;
      }

      /* Paystack's hosted page: every method enabled on the merchant account
         (card, bank transfer, USSD, …). */
      if (paymentMethod === "paystack") {
        const init = await api.initializePayment(order.id, paymentReturnUrl());
        if (!init?.authorizationUrl) {
          throw new Error(init?.error || "Payment could not be started. Please try again.");
        }
        sessionStorage.setItem(
          "sc-pending-payment",
          JSON.stringify({ orderId: order.id, reference: init.reference })
        );
        window.location.href = init.authorizationUrl;
        return;
      }

      // Bank transfer / pay on delivery — pending payment is the expected state.
      finishOrder(order);
    } catch (err) {
      setServerError(err?.message || "Checkout failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };
  if (cart.length === 0) {
    return (
      <div className="flex min-h-screen flex-col">
        <Navbar />
        <main className="flex flex-1 items-center justify-center px-4 pb-24 pt-16 text-center">
          <div>
            <p className="font-display text-3xl tracking-widest">YOUR BAG IS EMPTY</p>
            <p className="mt-3 text-sm text-muted-foreground">
              Add something sleek before checking out.
            </p>
            <Button className="mt-6" onClick={() => navigate("/shop")}>
              CONTINUE SHOPPING
            </Button>
          </div>
        </main>
        <Footer />
      </div>
    );
  }
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1 px-4 pb-24 pt-16 sm:px-6 lg:px-10">
        <button
          onClick={() => navigate("/shop")}
          className="mb-8 mt-6 inline-flex items-center gap-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
        >
          <ChevronLeft className="h-4 w-4" /> Continue shopping
        </button>
        <div className="mb-10">
          <p className="mb-2 text-xs font-semibold uppercase tracking-[0.3em] text-accent">
            CHECKOUT
          </p>
          <h1 className="font-display text-4xl tracking-wide sm:text-5xl">SECURE CHECKOUT</h1>
        </div>
        <div className="grid min-w-0 gap-10 lg:grid-cols-[1fr_420px]">
          <form id="checkout-form" className="min-w-0" onSubmit={submit} noValidate>
            <div className="border border-border p-6">
              <h2 className="font-display text-xl tracking-widest">SHIPPING DETAILS</h2>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <Field label="Full name" error={fieldErrors.fullName}>
                    <input
                      className={inputClass}
                      value={form.fullName}
                      onChange={(e) => setField("fullName", e.target.value)}
                      autoComplete="name"
                      placeholder="Your full name"
                    />
                  </Field>
                </div>
                <Field label="Email" error={fieldErrors.email}>
                  <input
                    type="email"
                    className={inputClass}
                    value={form.email}
                    onChange={(e) => setField("email", e.target.value)}
                    autoComplete="email"
                    placeholder="you@email.com"
                  />
                </Field>
                <Field label="Phone" error={fieldErrors.phone}>
                  <input
                    type="tel"
                    className={inputClass}
                    value={form.phone}
                    onChange={(e) => setField("phone", e.target.value)}
                    autoComplete="tel"
                    placeholder="+234 800 000 0000"
                  />
                </Field>
                <div className="sm:col-span-2">
                  <Field label="Delivery address" error={fieldErrors.address}>
                    <input
                      className={inputClass}
                      value={form.address}
                      onChange={(e) => setField("address", e.target.value)}
                      autoComplete="street-address"
                      placeholder="12 Allen Avenue, Ikeja"
                    />
                  </Field>
                </div>
                <Field label="City" error={fieldErrors.city}>
                  <input
                    className={inputClass}
                    value={form.city}
                    onChange={(e) => setField("city", e.target.value)}
                    autoComplete="address-level2"
                    placeholder="Ikeja"
                  />
                </Field>
                <Field label="State" error={fieldErrors.state}>
                  <input
                    className={inputClass}
                    value={form.state}
                    onChange={(e) => setField("state", e.target.value)}
                    autoComplete="address-level1"
                    placeholder="Lagos"
                  />
                </Field>
                <Field label="Country">
                  <input
                    className={inputClass}
                    value={form.country || country?.name || "Nigeria"}
                    readOnly
                    aria-label="Country"
                  />
                </Field>
                <Field label="Postal code (optional)" error={fieldErrors.postalCode}>
                  <input
                    className={inputClass}
                    value={form.postalCode}
                    onChange={(e) => setField("postalCode", e.target.value)}
                    autoComplete="postal-code"
                  />
                </Field>
                <div className="sm:col-span-2">
                  <Field label="Delivery notes (optional)">
                    <textarea
                      className={inputClass + " min-h-[72px] resize-none"}
                      value={form.notes}
                      onChange={(e) => setField("notes", e.target.value)}
                      placeholder="Landmark, gate code, etc."
                    />
                  </Field>
                </div>
              </div>
            </div>
            <div className="mt-6 border border-border p-6">
              <h2 className="font-display text-xl tracking-widest">PAYMENT</h2>
              <div className="mt-5 grid gap-3">
                {methods.map((m) => (
                  <label
                    key={m.value}
                    className={
                      "flex cursor-pointer items-start gap-3 border p-4 transition-colors " +
                      (paymentMethod === m.value
                        ? "border-accent bg-secondary/40"
                        : "border-border hover:border-foreground/40")
                    }
                  >
                    <input
                      type="radio"
                      name="paymentMethod"
                      value={m.value}
                      checked={paymentMethod === m.value}
                      onChange={() => setPaymentMethod(m.value)}
                      className="mt-1"
                    />
                    <span className="min-w-0">
                      <span className="block text-sm font-semibold">{m.label}</span>
                      <span className="mt-0.5 block text-xs text-muted-foreground">
                        {m.description}
                      </span>
                    </span>
                    <span className="ml-auto mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center">
                      {paymentMethod === m.value && <Check className="h-4 w-4 text-accent" />}
                    </span>
                  </label>
                ))}
              </div>
              {!cardAvailable && (
                <p className="mt-3 text-xs text-muted-foreground">
                  Card payment is not connected yet. Pay by bank transfer or on
                  delivery — we confirm your order as soon as payment lands.
                </p>
              )}
              {cardAvailable && (
                <p className="mt-3 flex items-start gap-2 text-xs text-muted-foreground">
                  <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  Payments are processed securely by Paystack. We verify every
                  transaction on our server before your order is confirmed.
                </p>
              )}
              {fallbackOrder && (
                <div className="mt-4 border border-border p-4">
                  <p className="text-xs uppercase tracking-widest text-muted-foreground">
                    Order {fallbackOrder.orderNumber} is saved
                  </p>
                  <Button
                    type="button"
                    className="mt-3 w-full"
                    disabled={submitting}
                    onClick={() => payOnHostedPage(fallbackOrder)}
                  >
                    PAY ON PAYSTACK PAGE · {formatPrice(fallbackOrder.total)}
                  </Button>
                </div>
              )}
            </div>
            {/* Mobile summary + CTA (the aside order summary is desktop-only) */}
            <div className="mt-6 border border-border bg-secondary/40 p-6 lg:hidden">
              <h2 className="font-display text-xl tracking-widest">YOUR ORDER</h2>
              <div className="mt-4 divide-y divide-border">
                {cart.map((i) => (
                  <div
                    key={`${i.productId}-${i.size}-${i.color}`}
                    className="flex items-center gap-3 py-3"
                  >
                    <img
                      src={i.image}
                      alt={i.name}
                      className="h-16 w-16 shrink-0 border border-border object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold uppercase tracking-wide">
                        {i.name}
                      </p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {i.size} / {i.color} × {i.quantity}
                      </p>
                    </div>
                    <span className="text-sm font-medium">
                      {formatPrice(i.price * i.quantity)}
                    </span>
                  </div>
                ))}
              </div>
              <div className="mt-4 space-y-1.5 border-t border-border pt-4 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Subtotal</span>
                  <span>{formatPrice(cartTotal)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Delivery</span>
                  <span>{shippingFee === 0 ? "Free" : formatPrice(shippingFee)}</span>
                </div>
                <div className="flex justify-between pt-2 font-semibold">
                  <span>Total</span>
                  <span className="font-display text-lg">{formatPrice(total)}</span>
                </div>
              </div>
              {serverError && (
                <p className="mt-4 border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                  {serverError}
                </p>
              )}
              <Button type="submit" className="mt-5 w-full" size="lg" disabled={submitting}>
                {submitting ? "PLACING ORDER…" : `PLACE ORDER · ${formatPrice(total)}`}
              </Button>
            </div>
          </form>
          <aside className="hidden lg:block">
            <div className="border border-border bg-secondary/40 p-6">
              <h2 className="font-display text-xl tracking-widest">YOUR ORDER</h2>
              <div className="mt-4 divide-y divide-border">
                {cart.map((i) => (
                  <div
                    key={`${i.productId}-${i.size}-${i.color}`}
                    className="flex items-center gap-3 py-3"
                  >
                    <img
                      src={i.image}
                      alt={i.name}
                      className="h-16 w-16 shrink-0 border border-border object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold uppercase tracking-wide">
                        {i.name}
                      </p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {i.size} / {i.color} × {i.quantity}
                      </p>
                    </div>
                    <span className="text-sm font-medium">
                      {formatPrice(i.price * i.quantity)}
                    </span>
                  </div>
                ))}
              </div>
              <div className="mt-4 space-y-1.5 border-t border-border pt-4 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Subtotal</span>
                  <span>{formatPrice(cartTotal)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Delivery</span>
                  <span>{shippingFee === 0 ? "Free" : formatPrice(shippingFee)}</span>
                </div>
                <div className="flex justify-between pt-2 font-semibold">
                  <span>Total</span>
                  <span className="font-display text-lg">{formatPrice(total)}</span>
                </div>
              </div>
              {serverError && (
                <p className="mt-4 border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                  {serverError}
                </p>
              )}
              <Button
                type="submit"
                form="checkout-form"
                className="mt-5 w-full"
                size="lg"
                disabled={submitting}
              >
                {submitting ? "PLACING ORDER…" : `PLACE ORDER · ${formatPrice(total)}`}
              </Button>
            </div>
            <p className="mt-4 flex items-center justify-center gap-2 text-xs text-muted-foreground">
              <Lock className="h-3.5 w-3.5" /> Secure checkout — your details stay on our server
            </p>
          </aside>
        </div>
      </main>
      <Footer />
    </div>
  );
}
