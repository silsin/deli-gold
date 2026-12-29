import { NextRequest, NextResponse } from "next/server";
import { products } from "@/lib/db";
import { error, serverError } from "@/lib/response";

export const runtime = "nodejs";

function requireBotKey(
  req: NextRequest
): { ok: true } | { error: string; status: number } {
  const botApiKey = process.env.BOT_API_KEY;
  if (!botApiKey) return { error: "BOT_API_KEY not configured", status: 500 };
  const provided = req.headers.get("x-bot-key");
  if (!provided || provided !== botApiKey)
    return { error: "احراز هویت ناموفق", status: 401 };
  return { ok: true };
}

export async function POST(req: NextRequest) {
  try {
    const auth = requireBotKey(req);
    if ("error" in auth) return error(auth.error, auth.status);

    let body: Record<string, unknown>;
    try {
      body = await req.json();
    } catch {
      return error("بدنه درخواست معتبر نیست", 400);
    }

    const {
      name,
      weight,
      karat,
      ajrat_percent,
      profit_percent,
      price,
      slug,
      category_id,
      images,
      videos,
      specs,
      published,
    } = body as {
      name?: string;
      weight?: number;
      karat?: number;
      ajrat_percent?: number;
      profit_percent?: number;
      price?: number;
      slug?: string;
      category_id?: string;
      images?: string[];
      videos?: string[];
      specs?: { label: string; value: string }[];
      published?: number;
    };

    if (!name || typeof name !== "string")
      return error("نام محصول الزامی است", 400);
    if (typeof weight !== "number" || weight <= 0)
      return error("وزن محصول الزامی است", 400);
    if (!slug || typeof slug !== "string")
      return error("اسلاگ محصول الزامی است", 400);

    const product = products.create({
      id: "",              // generateId() is called inside create()
      name,
      slug,
      description: null,
      price: typeof price === "number" ? price : 0,
      weight,
      karat: typeof karat === "number" ? karat : 18,
      stock: 1,
      images: JSON.stringify(Array.isArray(images) ? images : []),
      videos: JSON.stringify(Array.isArray(videos) ? videos : []),
      featured: 0,
      published: published === 1 ? 1 : 0,
      express_shipping: 0,
      low_wage: 0,
      coin: 0,
      new_arrival: 0,
      variants: "[]",
      specs: JSON.stringify(Array.isArray(specs) ? specs : []),
      ajrat_percent: typeof ajrat_percent === "number" ? ajrat_percent : null,
      ajrat_fixed: null,
      ajrat_override: typeof ajrat_percent === "number" ? 1 : 0,
      fixed_price: 0,
      profit_percent: typeof profit_percent === "number" ? profit_percent : 0,
      category_id: typeof category_id === "string" ? category_id : "",
    });

    return NextResponse.json({ id: product.id, slug: product.slug }, { status: 201 });
  } catch (e) {
    console.error("Bot product create error:", e);
    return serverError();
  }
}
