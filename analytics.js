(() => {
  "use strict";

  const site = "https://observatory.hamelberg-ai.com";
  if (location.origin !== site ||
      /bot\b|spider|crawler|headless|ChatGPT-User|Claude-User/i.test(navigator.userAgent)) return;

  const pages = new Set([
    "/", "/about/", "/contact/", "/edu/", "/methodology/", "/privacy/",
    "/pro/", "/report/", "/reports/", "/status/"
  ]);
  const pagePath = location.pathname.replace(/\/index(?:\.html)?$/, "/");
  const weeklyReport = /^\/reports\/weekly\/\d{4}-w\d{2}\/$/.test(pagePath);
  if (!pages.has(pagePath) && !weeklyReport) return;
  // The tag also reads location.href on a cached Back/Forward return. Normalise
  // the document alias before loading it, retaining filters and fragment links.
  if (location.pathname !== pagePath) {
    history.replaceState(history.state, "", pagePath + location.search + location.hash);
  }

  // Google Analytics choice is independent of private reading or research consent.
  const googleChoice = (() => {
    const key = 'aieo-google-analytics-choice-v1';
    let choice = null;
    try { const saved = localStorage.getItem(key); if (saved === 'granted' || saved === 'denied') choice = saved; } catch (_) {}
    let onChange = () => {};
    function clearGoogleCookies() {
      try {
        const names = document.cookie.split(';').map(x => x.trim().split('=')[0]).filter(x => /^_ga(?:_|$)|^_gid$|^_gat/.test(x));
        for (const name of names) {
          document.cookie = name + '=;Max-Age=0;path=/;SameSite=Lax';
          const parts = location.hostname.split('.');
          while (parts.length > 1) { document.cookie = name + '=;Max-Age=0;path=/;domain=.' + parts.join('.') + ';SameSite=Lax'; parts.shift(); }
        }
      } catch (_) {}
    }
    function set(value) {
      const previous = choice;
      choice = value;
      try { localStorage.setItem(key, value); } catch (_) {}
      if (value === 'denied') clearGoogleCookies();
      if (previous !== value) onChange(value);
      panel.hidden = true;
    }
    const style = document.createElement('style');
    style.textContent = '.aieo-ga-choice{position:fixed;z-index:99999;bottom:16px;left:16px;right:16px;max-width:820px;box-sizing:border-box;max-height:calc(100dvh - 32px);overflow:auto;margin:auto;padding:24px;background:#fff;color:#172b3b;border:1px solid #aebcc2;box-shadow:0 4px 20px #0002;font:16px/1.5 Arial,sans-serif}.aieo-ga-choice[hidden]{display:none}.aieo-ga-choice p{margin:0 0 12px;color:inherit}.aieo-ga-choice a{color:inherit;text-decoration:underline}.aieo-ga-choice__actions{display:flex;flex-wrap:wrap;gap:8px}.aieo-ga-choice button{padding:12px 16px;min-height:48px;background:white;color:#172b3b;border:1px solid #52646b;border-radius:4px;font:inherit;cursor:pointer}.aieo-ga-choice button[data-ga-choice="granted"]{color:#08796f;border:2px solid #08796f;font-weight:700}.aieo-ga-choice button:focus-visible,.aieo-ga-choice a:focus-visible{outline:3px solid #08796f;outline-offset:3px}.aieo-ga-settings{background:none;border:0;padding:0;color:inherit;font:inherit;text-decoration:underline;cursor:pointer}';
    document.head.appendChild(style);
    const panel = document.createElement('section');
    panel.className = 'aieo-ga-choice';
    panel.setAttribute('aria-label', 'Google Analytics choice');
    panel.hidden = choice !== null;
    panel.innerHTML = '<p><strong>Another cookie request? We understand.</strong><br>Would it be too much to ask for your help improving this independent website? Analytics cookies show which pages readers find useful. Your choice is optional and you can change it anytime. Without them, Google receives cookieless signals only. <a href="/privacy/">Privacy notice</a></p><div class="aieo-ga-choice__actions"><button type="button" data-ga-choice="granted">Allow analytics cookies</button><button type="button" data-ga-choice="denied">Continue without cookies</button></div>';
    panel.addEventListener('click', event => { const button = event.target.closest('[data-ga-choice]'); if (button) set(button.dataset.gaChoice); });
    document.body.appendChild(panel);
    const settings = document.createElement('button');
    settings.type = 'button'; settings.className = 'aieo-ga-settings'; settings.textContent = 'Google Analytics choice';
    settings.addEventListener('click', () => { panel.hidden = false; panel.querySelector('button').focus(); });
    (document.querySelector('footer nav') || document.querySelector('footer') || document.body).appendChild(settings);
    return { isGranted: () => choice === 'granted', listen: fn => { onChange = fn; } };
  })();


  const namedSources = new Map([
    ["google", "google"], ["google.com", "google"],
    ["chatgpt", "chatgpt"], ["chatgpt.com", "chatgpt"], ["chat.openai.com", "chatgpt"],
    ["claude", "claude"], ["claude.ai", "claude"], ["claude.com", "claude"]
  ]);
  const measurementId = "G-QC9205V7V7";
  const reportPathPattern = /^\/reports\/(?:.*\/)?([a-z0-9_-]+)\.pdf$/i;
  const permittedEvents = new Set([
    "quarterly_report_download", "newsletter_signup_click",
    "organisation_enquiry_click", "pro_interest_click"
  ]);
  function campaignFields() {
    const fields = {};
    if (!location.search) return fields;
    const query = new URL(location.origin + '/' + location.search).searchParams;
    for (const [key, field] of [['utm_source', 'campaign_source'], ['utm_medium', 'campaign_medium'],
                                ['utm_campaign', 'campaign_name'], ['utm_content', 'campaign_content']]) {
      const value = query.get(key);
      if (value && /^[a-z0-9][a-z0-9_.-]{0,79}$/i.test(value)) fields[field] = value;
    }
    return fields;
  }
  function referrerOrigin() {
    try {
      const url = new URL(document.referrer);
      return /^https?:$/.test(url.protocol) ? url.origin : '';
    } catch { return ''; }
  }
  function pageFields() {
    const fields = {page_location: site + pagePath, page_path: pagePath, page_referrer: ''};
    if (googleChoice.isGranted() && !restored) {
      fields.page_referrer = referrerOrigin();
      Object.assign(fields, campaignFields());
    }
    return fields;
  }
  let recorded = false;
  let tagStarted = false;
  let restored = false;

  function arrivalSource() {
    let host = "";
    try {
      const referrer = new URL(document.referrer);
      if (referrer.protocol === "http:" || referrer.protocol === "https:") host = referrer.hostname;
    } catch {}
    if (host === location.hostname) return "internal";
    const domain = host.replace(/^www\./, "");
    if (/^google\.(?:com|[a-z]{2,3}|(?:co|com)\.[a-z]{2})$/.test(domain)) return "google";
    const provider = namedSources.get(domain);
    if (provider) return provider;
    const tag = new URLSearchParams(location.search).get("utm_source")?.trim().toLowerCase();
    return namedSources.get(tag) || (host ? "other_referral" : "direct_or_unknown");
  }

  function trackEvent(name, params = {}) {
    if (!recorded || !permittedEvents.has(name)) return;
    const fields = { ...pageFields() };
    if (name === "quarterly_report_download" && /^[a-z0-9_-]{1,80}$/i.test(params.report_id)) {
      fields.report_id = params.report_id;
    }
    window.gtag("event", name, fields);
  }

  function startGoogleAnalytics() {
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () {
      window.dataLayer.push(arguments);
    };
    window.gtag("consent", "default", {
      analytics_storage: "denied",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied"
    });
    if (googleChoice.isGranted()) window.gtag("consent", "update", { analytics_storage: "granted" });
    window.gtag("js", new Date());
    window.gtag("config", measurementId, {
      page_path: pagePath, page_location: site + pagePath, page_referrer: "",
      // This script owns document and cached-return views. The stream's
      // "Page changes based on browser history events" must remain off too:
      // send_page_view:false alone does not disable that automatic trigger.
      send_page_view: false,
      allow_google_signals: false,
      allow_ad_personalization_signals: false
    });
    const script = document.createElement("script");
    script.async = true;
    script.referrerPolicy = "no-referrer";
    script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(measurementId)}`;
    document.head.appendChild(script);
  }

  function recordVisiblePage() {
    if (navigator.onLine === false || recorded || document.visibilityState !== "visible") return;
    recorded = true;
    if (!weeklyReport) fetch("https://tricsbvxamjzfeckivhz.supabase.co/rest/v1/rpc/observatory_record_page_view", {
      method: "POST",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      keepalive: true,
      headers: { apikey: "sb_publishable_MZIVSCpa5w6JAhSptPIqrQ_vTmzhbfF", "Content-Type": "application/json" },
      body: JSON.stringify({ p_path: pagePath, p_source: restored ? "direct_or_unknown" : arrivalSource() })
    }).catch(() => {});
    if (!tagStarted) {
      startGoogleAnalytics();
      tagStarted = true;
    }
    window.gtag("event", "page_view", pageFields());
  }

  googleChoice.listen(value => {
    if (!tagStarted) return;
    window.gtag("consent", "update", { analytics_storage: value });
    if (value === "granted" && !restored) {
      const fields = pageFields();
      if (fields.campaign_source || fields.page_referrer) {
        window.gtag("event", "campaign_details", {
          ...fields, source: fields.campaign_source, medium: fields.campaign_medium,
          campaign: fields.campaign_name, content: fields.campaign_content
        });
      }
    }
  });

  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[href]");
    if (!link) return;
    const url = new URL(link.href, site);
    const report = url.origin === site && reportPathPattern.exec(url.pathname);
    if (report) trackEvent("quarterly_report_download", { report_id: report[1] });
    const clickEvent = {
      "newsletter-signup": "newsletter_signup_click",
      "organisation-enquiry": "organisation_enquiry_click",
      "pro-interest": "pro_interest_click"
    }[link.closest("[data-analytics]")?.dataset.analytics];
    if (clickEvent) trackEvent(clickEvent);
  }, { passive: true });

  window.AIEOAnalytics = { trackEvent };
  window.addEventListener("pageshow", event => {
    if (!event.persisted) return;
    restored = true;
    recorded = false;
    recordVisiblePage();
  });
  document.addEventListener("visibilitychange", recordVisiblePage);
  window.addEventListener("online", recordVisiblePage);
  recordVisiblePage();
})();
