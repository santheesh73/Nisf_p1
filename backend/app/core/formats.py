"""Names the UI and API clients use for the same platform, mapped to one."""

_PLATFORM_ALIASES = {
    "website": "web",
    "twitter": "x",
    "x_twitter": "x",
    "facebook_ads": "facebook",
    "google ads": "google_ads",
}


def canonical_platform(platform: str | None) -> str:
    name = (platform or "web").strip().lower()
    return _PLATFORM_ALIASES.get(name, name)
