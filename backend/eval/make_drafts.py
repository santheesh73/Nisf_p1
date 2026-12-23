"""Writes eval/drafts.json: 50 ordinary first drafts for the blind test.

They are deliberately plausible (what a busy owner would really type), not strawmen: beating spam proves
nothing. Every fact a rewrite may use is in the draft or its brief.
"""

import json
from pathlib import Path

# (draft, brief, content_type, tone, platform)
D = [
    ("Our bakery makes fresh sourdough every morning. Come and visit us in the town centre.", "Local bakery; opens 7am; sourdough baked daily", "social_media", "friendly", "instagram"),
    ("We offer bookkeeping for freelancers. Monthly plans start at $49 and include tax reports.", "Freelancers who hate admin", "ad_copy", "clear", "web"),
    ("Join our gym this month. We have new equipment and friendly coaches for beginners.", "Neighbourhood gym; people who feel nervous about gyms", "ad_copy", "friendly", "instagram"),
    ("Our app helps you track your spending and save money. Download it for free.", "Budgeting app; links to bank accounts; free tier", "marketing", "clear", "web"),
    ("We sell handmade leather wallets. They are durable and come with a 5 year warranty.", "Gift buyers; made in small batches", "ad_copy", "luxury", "web"),
    ("Book a cleaner online in a few minutes. All our cleaners are vetted and insured.", "Home cleaning; busy parents", "ad_copy", "persuasive", "google_ads"),
    ("Learn to play guitar with our online lessons. You can study at your own pace.", "Adult beginners; 10-minute lessons", "marketing", "friendly", "web"),
    ("Our software helps HR teams manage leave requests in one place instead of spreadsheets.", "HR managers at 50-500 person companies", "social_media", "professional", "linkedin"),
    ("Try our new cold brew. It is smooth, not too bitter, and available in cans.", "Launch; 150mg caffeine; oat milk version", "social_media", "playful", "instagram"),
    ("We repair phones while you wait. Most screens are fixed within an hour.", "City-centre repair shop", "ad_copy", "clear", "google_ads"),
    ("Our meal kits come with everything you need to cook dinner in 20 minutes.", "Couples who work late; skip any week", "ad_copy", "persuasive", "instagram"),
    ("This webinar explains how to prepare your company for a security audit. Register now.", "IT leads; 45 minutes; includes checklist", "email", "professional", "email"),
    ("Our plants arrive healthy or we replace them. Delivery is available across the country.", "People who kill houseplants", "marketing", "friendly", "web"),
    ("We build websites for restaurants with online menus and table booking included.", "Independent restaurants; no monthly fees", "social_media", "professional", "linkedin"),
    ("Get a quote for your home insurance online. It takes about five minutes.", "First-time home owners", "ad_copy", "clear", "google_ads"),
    ("Our kids coding camp runs for one week in July. No experience is needed.", "Parents of 8-12 year olds; small groups of 8", "email", "friendly", "email"),
    ("This backpack is waterproof and has a laptop sleeve. It is good for commuting.", "Cyclists; fits a 16-inch laptop", "ad_copy", "bold", "instagram"),
    ("We provide language tutors for one to one video lessons at times that suit you.", "Professionals moving abroad", "marketing", "professional", "web"),
    ("Our candles are made from soy wax and burn for about 50 hours.", "Gift buyers; four scents", "social_media", "luxury", "instagram"),
    ("Manage your rental properties from one dashboard. Track rent, repairs and documents.", "Landlords with 2-20 units", "ad_copy", "clear", "web"),
    ("Our dentist clinic is taking new patients. Evening appointments are available.", "Office workers; open until 8pm on weekdays", "ad_copy", "friendly", "google_ads"),
    ("The new electric scooter goes 40 km on a charge and folds up for the train.", "Commuters; weighs 13 kg", "ad_copy", "bold", "web"),
    ("We write CVs and LinkedIn profiles for people changing careers.", "Mid-career switchers; two rounds of edits", "marketing", "professional", "linkedin"),
    ("Our noise cancelling headphones have a 30 hour battery and are comfortable to wear.", "Open-plan office workers", "ad_copy", "persuasive", "web"),
    ("Donate to our shelter to help us feed and house rescued dogs this winter.", "$20 feeds one dog for a week", "email", "friendly", "email"),
    ("We rent camping gear so you do not need to buy it. Pick up on Friday, return on Monday.", "First-time campers", "social_media", "playful", "instagram"),
    ("Our tool checks your website for accessibility problems and explains how to fix them.", "Web developers; free scan for one page", "marketing", "clear", "web"),
    ("Order your groceries before noon and we will deliver them the same evening.", "Families; $4 delivery", "ad_copy", "clear", "google_ads"),
    ("We offer photography packages for small weddings with fewer than 50 guests.", "Couples planning intimate weddings; photos in 3 weeks", "marketing", "luxury", "web"),
    ("Our standing desk is easy to assemble and has a 10 year guarantee.", "Remote workers; assembled in 15 minutes", "ad_copy", "persuasive", "web"),
    ("Improve your sleep with our app. It has stories, sounds and a simple sleep diary.", "People who scroll at night; 7-day trial", "ad_copy", "friendly", "instagram"),
    ("We help online shops answer customer questions faster with a shared inbox.", "E-commerce teams of 3-15 people", "social_media", "professional", "linkedin"),
    ("Our running club meets every Tuesday at 6pm. All speeds are welcome.", "Free; coffee afterwards", "social_media", "friendly", "instagram"),
    ("This course teaches the basics of data analysis with spreadsheets in four weeks.", "Marketing assistants; two hours a week", "marketing", "educational", "web"),
    ("We offer airport parking with a free shuttle every 15 minutes.", "Early flights; from $9 a day", "ad_copy", "clear", "google_ads"),
    ("Our reusable water bottle keeps drinks cold for 24 hours.", "Hikers; 750 ml; dishwasher safe", "ad_copy", "bold", "instagram"),
    ("Send contracts and get them signed online. It works on any device.", "Freelancers and small agencies; first 3 documents free", "ad_copy", "clear", "web"),
    ("We are a pet sitting service. We send photo updates while you are away.", "Cat owners going on holiday; insured sitters", "marketing", "friendly", "web"),
    ("Our spring sale has started. Selected furniture is reduced by up to 30 percent.", "Ends on Sunday", "email", "urgent", "email"),
    ("We install solar panels and handle the paperwork for you.", "Home owners worried about hassle; 25-year panel warranty", "ad_copy", "professional", "web"),
    ("Our hot sauce is made with local chillies and comes in three heat levels.", "Food lovers; mild, hot, very hot", "social_media", "playful", "instagram"),
    ("Schedule social media posts for all your accounts from one calendar.", "Solo marketers; plans from $12 a month", "ad_copy", "clear", "web"),
    ("We run guided walking tours of the old town every day at 10am and 3pm.", "Tourists; two hours; pay what you want", "marketing", "friendly", "web"),
    ("Our baby monitor has a clear picture at night and works without wifi.", "New parents worried about privacy", "ad_copy", "persuasive", "web"),
    ("Upgrade to the annual plan and get two months free.", "Existing monthly customers", "email", "clear", "email"),
    ("We offer legal advice for startups at a fixed price, so there are no surprises.", "Founders before first funding round", "social_media", "professional", "linkedin"),
    ("Our tea subscription sends you three new teas every month.", "Tea drinkers bored of supermarket brands; cancel anytime", "ad_copy", "friendly", "instagram"),
    ("This air fryer cooks for a family of four and is easy to clean.", "Busy parents; 6-litre basket", "ad_copy", "persuasive", "web"),
    ("Our translation team covers 30 languages and returns most documents in two days.", "Companies selling abroad", "marketing", "professional", "web"),
    ("Come to our open day and see the school, meet teachers and ask questions.", "Parents of children starting at age 5; Saturday 10am to 1pm", "email", "friendly", "email"),
]  # fmt: skip

if __name__ == "__main__":
    rows = [
        {"id": f"d{i:02d}", "text": t, "brief": b, "content_type": c, "tone": tone, "platform": p, "brand_terms": []}
        for i, (t, b, c, tone, p) in enumerate(D, start=1)
    ]
    Path(__file__).with_name("drafts.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
    print(len(rows), "drafts")
