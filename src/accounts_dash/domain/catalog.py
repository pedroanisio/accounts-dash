"""The services the tool knows about: the built-in ones and the ones the person added."""
from __future__ import annotations

import urllib.parse

from .models import Registry, ServiceEntry

# Services offered as presets and looked for by "Suggest from history".
# (name, start URL, hosts). A host starting with "." matches any subdomain. A host followed by
# the start of a path is for a service that has one account per address: a site, a channel
# (see domain.matching.ServiceIndex).
BUILTIN_SERVICES: list[ServiceEntry] = [
    ("Gmail", "https://mail.google.com/", ["mail.google.com"]),
    ("Outlook", "https://outlook.live.com/mail/",
     ["outlook.live.com", "outlook.office.com", "outlook.office365.com", "outlook.cloud.microsoft"]),
    ("Google Keep", "https://keep.google.com/", ["keep.google.com"]),
    ("Google Cloud", "https://console.cloud.google.com/", ["console.cloud.google.com"]),
    ("Google Admin", "https://admin.google.com/", ["admin.google.com"]),
    ("Google Ads", "https://ads.google.com/", ["ads.google.com"]),
    ("Google Analytics", "https://analytics.google.com/", ["analytics.google.com"]),
    ("Firebase", "https://console.firebase.google.com/", ["console.firebase.google.com"]),
    ("Google AI Studio", "https://aistudio.google.com/", ["aistudio.google.com"]),
    ("YouTube", "https://www.youtube.com/", ["www.youtube.com", "youtube.com", "m.youtube.com"]),
    # A channel's id is UC and 22 more characters. History also holds “/channel/UC” alone, which is no channel's address.
    ("YouTube Studio", "https://studio.youtube.com/",
     ["studio.youtube.com", r"studio.youtube.com/channel/(UC[\w-]{22})"]),
    ("Claude", "https://claude.ai/", ["claude.ai"]),
    ("Claude Console", "https://platform.claude.com/", ["platform.claude.com", "console.anthropic.com"]),
    ("ChatGPT", "https://chatgpt.com/", ["chatgpt.com"]),
    ("OpenAI Platform", "https://platform.openai.com/", ["platform.openai.com"]),
    ("DigitalOcean", "https://cloud.digitalocean.com/", ["cloud.digitalocean.com"]),
    ("AWS", "https://console.aws.amazon.com/", ["console.aws.amazon.com", ".console.aws.amazon.com"]),
    ("Azure", "https://portal.azure.com/", ["portal.azure.com"]),
    ("Cloudflare", "https://dash.cloudflare.com/", ["dash.cloudflare.com"]),
    ("Hetzner", "https://console.hetzner.cloud/", ["console.hetzner.cloud", "console.hetzner.com"]),
    ("GitHub", "https://github.com/", ["github.com"]),
    ("GitLab", "https://gitlab.com/", ["gitlab.com"]),
    ("Bitbucket", "https://bitbucket.org/", ["bitbucket.org"]),
    ("Vercel", "https://vercel.com/dashboard", ["vercel.com"]),
    ("Netlify", "https://app.netlify.com/", ["app.netlify.com"]),
    ("Render", "https://dashboard.render.com/", ["dashboard.render.com"]),
    ("Railway", "https://railway.com/dashboard", ["railway.com", "railway.app"]),
    ("Fly.io", "https://fly.io/dashboard", ["fly.io"]),
    ("Supabase", "https://supabase.com/dashboard", ["supabase.com", "app.supabase.com"]),
    ("MongoDB Atlas", "https://cloud.mongodb.com/", ["cloud.mongodb.com"]),
    ("Stripe", "https://dashboard.stripe.com/", ["dashboard.stripe.com"]),
    ("Sentry", "https://sentry.io/", ["sentry.io", ".sentry.io"]),
    ("Datadog", "https://app.datadoghq.com/", ["app.datadoghq.com"]),
    ("Docker Hub", "https://hub.docker.com/", ["hub.docker.com"]),
    ("npm", "https://www.npmjs.com/", ["www.npmjs.com"]),
    ("Slack", "https://app.slack.com/", ["app.slack.com"]),
    ("Notion", "https://www.notion.so/", ["www.notion.so", "notion.so"]),
    ("Linear", "https://linear.app/", ["linear.app"]),
    ("Figma", "https://www.figma.com/", ["www.figma.com"]),
    ("Atlassian", "https://home.atlassian.com/", ["home.atlassian.com", ".atlassian.net"]),
    # A Confluence site is at <site>.atlassian.net/wiki, on the host Jira uses too.
    ("Confluence", "https://home.atlassian.com/", [".atlassian.net/wiki"]),
    ("ElevenLabs", "https://elevenlabs.io/app", ["elevenlabs.io"]),
    ("Hugging Face", "https://huggingface.co/", ["huggingface.co"]),
    ("Facebook", "https://www.facebook.com/", ["www.facebook.com", "facebook.com", "m.facebook.com"]),
    ("Meta Business", "https://business.facebook.com/", ["business.facebook.com"]),
    ("Instagram", "https://www.instagram.com/", ["www.instagram.com", "instagram.com"]),
    ("Threads", "https://www.threads.com/", ["www.threads.com", "threads.com", "www.threads.net", "threads.net"]),
    ("Messenger", "https://www.messenger.com/", ["www.messenger.com", "messenger.com"]),
    ("WhatsApp", "https://web.whatsapp.com/", ["web.whatsapp.com"]),
    # A site with pages for other people under its own subdomains (a blog, a newsletter) is matched by
    # its main host only: reading someone's page is no sign of an account.
    ("Reddit", "https://www.reddit.com/", ["www.reddit.com", "reddit.com", "old.reddit.com"]),
    ("X", "https://x.com/", ["x.com", "twitter.com", "www.twitter.com"]),
    ("LinkedIn", "https://www.linkedin.com/", ["www.linkedin.com", "linkedin.com"]),
    ("TikTok", "https://www.tiktok.com/", ["www.tiktok.com", "tiktok.com"]),
    ("Pinterest", "https://www.pinterest.com/", ["pinterest.com", ".pinterest.com"]),
    ("Tumblr", "https://www.tumblr.com/", ["www.tumblr.com", "tumblr.com"]),
    ("Quora", "https://www.quora.com/", ["quora.com", ".quora.com"]),
    ("Bluesky", "https://bsky.app/", ["bsky.app"]),
    ("Discord", "https://discord.com/channels/@me", ["discord.com"]),
    ("Twitch", "https://www.twitch.tv/", ["www.twitch.tv", "twitch.tv", "m.twitch.tv", "dashboard.twitch.tv"]),
    ("Telegram", "https://web.telegram.org/", ["web.telegram.org"]),
    ("Snapchat", "https://www.snapchat.com/web", ["www.snapchat.com", "web.snapchat.com"]),
    ("Medium", "https://medium.com/", ["medium.com"]),
    ("Substack", "https://substack.com/", ["substack.com"]),
    ("Patreon", "https://www.patreon.com/", ["www.patreon.com", "patreon.com"]),
    ("Product Hunt", "https://www.producthunt.com/", ["www.producthunt.com", "producthunt.com"]),
    ("Hacker News", "https://news.ycombinator.com/", ["news.ycombinator.com"]),
    ("Stack Overflow", "https://stackoverflow.com/", ["stackoverflow.com", ".stackoverflow.com"]),
    ("Namecheap", "https://ap.www.namecheap.com/", ["ap.www.namecheap.com"]),
    ("GoDaddy", "https://account.godaddy.com/", ["account.godaddy.com", "dcc.godaddy.com"]),
    ("Twilio", "https://console.twilio.com/", ["console.twilio.com"]),
    ("Resend", "https://resend.com/", ["resend.com"]),
]

# Where one sign-in holds several accounts of a service, the address of one is refused while
# another is in use. It is then opened through an address that asks which account to use and
# goes on to it. {address} stands for the account's address.
SWITCHERS = {"YouTube Studio": "https://www.youtube.com/channel_switcher?next={address}"}


def switcher(service: str, address: str) -> str:
    """The address through which this address of a service is opened, "" when it opens as it is."""
    pattern = SWITCHERS.get(service)
    return pattern.format(address=urllib.parse.quote(address, safe="")) if pattern else ""


def all_services(data: Registry) -> list[ServiceEntry]:
    """Built-in services, then the ones added in the dashboard."""
    own = [(s["name"], s["url"], [urllib.parse.urlsplit(s["url"]).hostname or ""])
           for s in data["services"]]
    return BUILTIN_SERVICES + own
