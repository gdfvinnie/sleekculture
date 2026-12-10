"use strict";
import { useMemo, useState, useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { Navbar } from "@/components/Navbar";
import { Footer } from "@/components/Footer";
import { ProductCard } from "@/components/ProductCard";
import { Button } from "@/components/ui/button";
import { useProducts } from "@/hooks/useProducts";
import { useCountry } from "@/context/CountryContext";
import { cn } from "@/lib/utils";

const CATEGORIES = ["All", "New Arrivals", "Hoodies", "T-Shirts", "Tank Tops", "Accessories"];

/* Price bands are defined in the store's base currency (USD) and labelled in
   whichever currency the visitor is shopping in. */
const PRICE_FILTERS = [
  { min: 0, max: Infinity },
  { min: 0, max: 100 },
  { min: 100, max: 200 },
  { min: 200, max: Infinity },
];

/* Sidebar / homepage names → the category stored on the products. */
const SUBCATEGORY_ALIASES = {
  "Sleek Tee": "T-Shirts",
  "Sleek Tee Shirt": "T-Shirts",
  "Sleek Tank Tee": "Tank Tops",
  "Sleek Hoodies": "Hoodies",
  "Sleek Hoodie": "Hoodies",
  "T-shirts": "T-Shirts",
  "t-shirts": "T-Shirts",
  "T-shirt": "T-Shirts",
  Tees: "T-Shirts",
  Shirts: "T-Shirts",
  Caps: "Accessories",
  Cap: "Accessories",
  Hat: "Accessories",
  Hats: "Accessories",
  "Sleek Hat": "Accessories",
  "Sleek Hats": "Accessories",
};

const ALL_CATEGORY_VALUES = new Set(CATEGORIES.filter((c) => c !== "All").map((c) => c.toLowerCase()));

export default function Shop({ fixedCategory, fixedLabel }) {
  const { data: products = [], isLoading } = useProducts();
  const { formatPrice } = useCountry();
  const [searchParams] = useSearchParams();
  const [category, setCategory] = useState(fixedCategory ?? "All");
  const [subcategory, setSubcategory] = useState(null);
  const [priceIdx, setPriceIdx] = useState(0);
  const [filterOpen, setFilterOpen] = useState(false);

  /* Read the URL whenever it changes so any sidebar/homepage link lands on the
     right products. An unknown value is treated as "all products" rather than
     producing an empty grid. */
  useEffect(() => {
    if (fixedCategory) return;
    const sub = searchParams.get("subcategory");
    const cat = searchParams.get("category");

    if (sub) {
      const normalized = SUBCATEGORY_ALIASES[sub] ?? sub;
      const known =
        ALL_CATEGORY_VALUES.has(normalized.toLowerCase()) ||
        products.some(
          (p) =>
            (p.category || "").toLowerCase() === normalized.toLowerCase() ||
            (p.subcategory || "").toLowerCase() === normalized.toLowerCase()
        );
      setSubcategory(known ? normalized : null);
      setCategory("All");
      return;
    }

    setSubcategory(null);
    if (cat && CATEGORIES.includes(cat)) setCategory(cat);
    else if (!cat) setCategory("All");
  }, [searchParams, fixedCategory, products]);

  const filtered = useMemo(() => {
    const { min, max } = PRICE_FILTERS[priceIdx];
    const sub = (subcategory || "").toLowerCase();
    return products.filter((p) => {
      const pCategory = (p.category || "").toLowerCase();
      const pSub = (p.subcategory || "").toLowerCase();
      const matchesCategory =
        category === "All" ||
        (category === "New Arrivals" ? p.isNew : pCategory === category.toLowerCase());
      const matchesSubcategory = !sub || pSub === sub || pCategory === sub;
      const matchesPrice = p.price >= min && p.price < max;
      return matchesCategory && matchesSubcategory && matchesPrice;
    });
  }, [products, category, subcategory, priceIdx]);

  const title = subcategory ?? fixedLabel ?? fixedCategory ?? "SHOP ALL";
  const hasFilters = Boolean(subcategory) || category !== "All" || priceIdx !== 0;

  const resetFilters = () => {
    setSubcategory(null);
    setCategory(fixedCategory ?? "All");
    setPriceIdx(0);
  };

  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1 pt-16">
        <div className="px-4 py-10 sm:px-6 lg:px-10">
          {/* Header */}
          <header className="mb-8 text-center">
            <p className="mb-2 text-xs font-semibold uppercase tracking-[0.3em] text-accent">
              SLEEKCULTURE
            </p>
            <h1 className="font-display text-4xl tracking-wide sm:text-5xl md:text-6xl">
              {title.toUpperCase()}
            </h1>
          </header>

          {/* Controls */}
          <div className="mb-8 flex flex-col items-center gap-4 border-y border-border py-4 md:flex-row md:justify-between">
            {!fixedCategory && (
              <div className="-mx-4 flex w-[calc(100%+2rem)] snap-x gap-1 overflow-x-auto px-4 md:mx-0 md:w-auto md:flex-wrap md:justify-start md:px-0">
                {CATEGORIES.map((c) => (
                  <button
                    key={c}
                    onClick={() => {
                      // Choosing a top-level category clears any subcategory,
                      // which is what previously produced an empty grid.
                      setSubcategory(null);
                      setCategory(c);
                    }}
                    className={cn(
                      "shrink-0 snap-start whitespace-nowrap px-4 py-2 font-display text-sm tracking-[0.2em] transition-colors",
                      category === c && !subcategory
                        ? "bg-foreground text-background"
                        : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {c.toUpperCase()}
                  </button>
                ))}
              </div>
            )}
            <div className="relative flex items-center gap-4">
              <span className="text-xs uppercase tracking-widest text-muted-foreground">
                {filtered.length} product{filtered.length === 1 ? "" : "s"}
              </span>
              <Button variant="outline" size="sm" onClick={() => setFilterOpen((o) => !o)}>
                FILTER
              </Button>
              <AnimatePresence>
                {filterOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: -8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                    className="absolute right-0 top-12 z-20 w-56 border border-border bg-background p-2 shadow-lg"
                  >
                    {PRICE_FILTERS.map((f, i) => (
                      <button
                        key={i}
                        onClick={() => {
                          setPriceIdx(i);
                          setFilterOpen(false);
                        }}
                        className={cn(
                          "block w-full px-3 py-2 text-left text-sm transition-colors hover:bg-secondary",
                          priceIdx === i && "font-semibold"
                        )}
                      >
                        {i === 0
                          ? "All prices"
                          : f.max === Infinity
                            ? `Over ${formatPrice(f.min)}`
                            : f.min === 0
                              ? `Under ${formatPrice(f.max)}`
                              : `${formatPrice(f.min)} – ${formatPrice(f.max)}`}
                      </button>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>

          {/* Grid */}
          {isLoading ? (
            <p className="py-20 text-center text-sm text-muted-foreground">Loading products…</p>
          ) : filtered.length === 0 ? (
            <div className="py-24 text-center">
              <p className="font-display text-2xl tracking-widest">NO PRODUCTS HERE YET</p>
              <p className="mx-auto mt-2 max-w-sm text-sm text-muted-foreground">
                {hasFilters
                  ? "Nothing in the collection matches this selection right now."
                  : "This collection is being restocked. Check back shortly."}
              </p>
              <div className="mt-6 flex flex-wrap justify-center gap-3">
                {hasFilters && (
                  <Button variant="outline" onClick={resetFilters}>
                    CLEAR FILTERS
                  </Button>
                )}
                <Button asChild>
                  <Link to="/shop">SHOP ALL PRODUCTS</Link>
                </Button>
              </div>
            </div>
          ) : (
            <motion.div
              layout
              className="grid grid-cols-2 gap-x-4 gap-y-10 sm:gap-x-5 md:grid-cols-3 lg:grid-cols-4"
            >
              {filtered.map((p, i) => (
                <ProductCard key={p.id} product={p} index={i} />
              ))}
            </motion.div>
          )}
        </div>
      </main>
      <Footer />
    </div>
  );
}
