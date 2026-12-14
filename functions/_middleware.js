// Passcode gate for the whole site (Cloudflare Pages Functions).
//
// Secrets: PASSCODE (typed by subscribers) and FEED_KEY (part of the feed
// addresses, because calendar apps cannot type a passcode). Without both, the
// site serves nothing. Changing PASSCODE signs browsers out but leaves calendar
// subscriptions working; changing FEED_KEY breaks every subscription.

const COOKIE = "litcal";
const DEFAULT_SIGNUP_URL = "https://newworldgradual.com/api/subscribe";

const enc = new TextEncoder();

async function hmac(key, msg) {
  const k = await crypto.subtle.importKey("raw", enc.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", k, enc.encode(msg));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// Compare fixed-length digests so timing says nothing about the secret.
async function same(key, a, b) {
  const [x, y] = await Promise.all([hmac(key, a), hmac(key, b)]);
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x.charCodeAt(i) ^ y.charCodeAt(i);
  return diff === 0;
}

const normalize = (s) => String(s || "").trim().toLowerCase();

function headers(extra) {
  return { "Cache-Control": "private, no-store", "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer", ...extra };
}

async function asset(env, request, path) {
  const url = new URL(request.url);
  url.pathname = path;
  const res = await env.ASSETS.fetch(new Request(url, request));
  const out = new Response(res.body, res);
  out.headers.set("X-Robots-Tag", "noindex");
  out.headers.set("Cache-Control", "private, max-age=3600");
  return out;
}

function gatePage(signupUrl, wrong) {
  const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Saints &amp; Feast Days Calendar — Mary's Crown Press</title>
<style>
body{font:17px/1.5 Georgia,serif;margin:0;background:#f7f1e3;color:#222}
main{max-width:26rem;margin:0 auto;padding:2rem 1.25rem}
h1{font-size:1.6rem;line-height:1.25;color:#7a1f2b}
section{background:#fff;border:1px solid #e0d5bb;border-radius:8px;padding:1.25rem;margin:1.25rem 0}
h2{font-size:1.15rem;margin-top:0}
label{display:block;margin:.6rem 0 .2rem}
input{width:100%;box-sizing:border-box;font:inherit;padding:.55rem;border:1px solid #999;border-radius:4px}
button{font:inherit;margin-top:1rem;padding:.6rem 1.2rem;background:#7a1f2b;color:#fff;border:0;border-radius:4px;cursor:pointer}
.err{color:#a10000}.small{font-size:.85rem;color:#555}.hp{position:absolute;left:-9999px}
</style></head><body><main>
<h1>Saints &amp; Feast Days Calendar</h1>
<p>A welcome gift for subscribers of Mary's Crown Press: one event a day from the modern, 1962 and historical calendars.</p>
<section>
<h2>Enter your passcode</h2>
${wrong ? '<p class="err" role="alert">That passcode did not match. It is in your welcome email.</p>' : ""}
<form method="post" action="/unlock">
<label for="passcode">Passcode</label>
<input id="passcode" name="passcode" type="text" autocomplete="off" autocapitalize="none" spellcheck="false" required>
<button type="submit">Open the calendar</button>
</form>
</section>
<section>
<h2>No passcode yet?</h2>
<p>Join the mailing list and we will email it to you.</p>
<form method="post" action="${signupUrl.replace(/"/g, "&quot;")}">
<label for="name">Name (optional)</label>
<input id="name" name="name" type="text" maxlength="200" autocomplete="name">
<label for="email">Email</label>
<input id="email" name="email" type="email" maxlength="254" autocomplete="email" required>
<div class="hp" aria-hidden="true"><label for="website">Leave this empty</label><input id="website" name="website" type="text" tabindex="-1" autocomplete="off"></div>
<button type="submit">Sign up</button>
<p class="small">This is the same list as the New World Gradual mailing list.</p>
</form>
</section>
</main></body></html>`;
  return new Response(html, { status: wrong ? 401 : 200, headers: headers({ "Content-Type": "text/html; charset=utf-8" }) });
}

export async function onRequest({ request, env }) {
  if (!env.PASSCODE || !env.FEED_KEY) {
    return new Response("Not available yet.", { status: 503, headers: headers() });
  }
  const url = new URL(request.url);
  const path = url.pathname;

  // Keyed addresses for calendar apps: /k/<FEED_KEY>/feeds/new-us.ics
  const keyed = path.match(/^\/k\/([^/]+)(\/.*)$/);
  if (keyed) {
    if (!(await same(env.FEED_KEY, keyed[1], env.FEED_KEY))) {
      return new Response("Not found", { status: 404, headers: headers() });
    }
    return asset(env, request, keyed[2]);
  }

  const session = await hmac(env.FEED_KEY, "session:" + env.PASSCODE);

  if (path === "/unlock" && request.method === "POST") {
    let given = "";
    try {
      given = normalize((await request.formData()).get("passcode"));
    } catch {
      // not a form: treated as a wrong passcode
    }
    if (!(await same(env.FEED_KEY, given, normalize(env.PASSCODE)))) {
      return gatePage(env.SIGNUP_URL || DEFAULT_SIGNUP_URL, true);
    }
    return new Response(null, {
      status: 303,
      headers: headers({
        Location: "/",
        "Set-Cookie": `${COOKIE}=${session}; Path=/; Max-Age=31536000; HttpOnly; Secure; SameSite=Lax`,
      }),
    });
  }

  const cookie = (request.headers.get("Cookie") || "").match(/(?:^|;\s*)litcal=([0-9a-f]{64})(?:;|$)/);
  if (!cookie || !(await same(env.FEED_KEY, cookie[1], session))) {
    if (path === "/") return gatePage(env.SIGNUP_URL || DEFAULT_SIGNUP_URL, false);
    return new Response(null, { status: 303, headers: headers({ Location: "/" }) });
  }

  if (path === "/session.json") {
    return Response.json({ feedBase: `/k/${env.FEED_KEY}/` }, { headers: headers() });
  }
  return asset(env, request, path);
}
