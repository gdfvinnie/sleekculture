"use strict";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Navbar } from "@/components/Navbar";
import { Footer } from "@/components/Footer";
import { Button } from "@/components/ui/button";
import { useOrders } from "@/context/OrdersContext";

/**
 * Landing page after Paystack's hosted checkout.
 *
 * Paystack appends `?trxref=…&reference=…` to the callback URL. The order id
 * was stashed in sessionStorage before the redirect, so the page works whether
 * or not the gateway preserved the query string. The backend does the actual
 * verification — this page only reports the result.
 */
export default function PaymentReturn() {
  const [searchParams] = useSearchParams();
  const { verifyPayment } = useOrders();
  const navigate = useNavigate();
  const [state, setState] = useState({ status: "checking", message: "Confirming your payment…" });

  useEffect(() => {
    let cancelled = false;
    const search = window.location.search.replace(/^\?/, "");
    const hashQuery = window.location.hash.includes("?")
      ? window.location.hash.split("?")[1]
      : "";
    const params = new URLSearchParams(search || hashQuery);

    let pending = null;
    try {
      pending = JSON.parse(sessionStorage.getItem("sc-pending-payment") || "null");
    } catch {
      pending = null;
    }

    const orderId = pending?.orderId || params.get("order") || searchParams.get("order");
    const reference =
      params.get("reference") ||
      params.get("trxref") ||
      pending?.reference ||
      "";

    if (!orderId) {
      setState({
        status: "error",
        message: "We couldn't match this payment to an order. Please contact support with your receipt.",
      });
      return;
    }

    verifyPayment(orderId, reference)
      .then((result) => {
        if (cancelled) return;
        if (result?.verified && result.order) {
          sessionStorage.removeItem("sc-pending-payment");
          navigate(`/order-confirmation/${orderId}`, { replace: true, state: { order: result.order } });
          return;
        }
        setState({
          status: "error",
          message:
            result?.error ||
            "Your payment could not be confirmed. If you were charged, contact us with your receipt and we'll complete the order.",
        });
      })
      .catch((err) => {
        if (cancelled) return;
        setState({
          status: "error",
          message: err?.message || "We couldn't confirm the payment. Please contact support.",
        });
      });

    return () => {
      cancelled = true;
    };
    // Runs once for the redirect landing.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex flex-1 items-center justify-center px-4 pb-24 pt-16">
        <div className="w-full max-w-md border border-border p-8 text-center">
          {state.status === "checking" ? (
            <>
              <p className="font-display text-2xl tracking-widest">CONFIRMING PAYMENT</p>
              <p className="mt-3 text-sm text-muted-foreground">{state.message}</p>
            </>
          ) : (
            <>
              <p className="font-display text-2xl tracking-widest text-destructive">
                PAYMENT NOT CONFIRMED
              </p>
              <p className="mt-3 text-sm text-muted-foreground">{state.message}</p>
              <Button className="mt-6 w-full" onClick={() => navigate("/contact")}>
                CONTACT SUPPORT
              </Button>
              <Button
                variant="outline"
                className="mt-3 w-full"
                onClick={() => navigate("/shop")}
              >
                BACK TO SHOP
              </Button>
            </>
          )}
        </div>
      </main>
      <Footer />
    </div>
  );
}
