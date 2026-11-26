"""The services the tool knows about: the built-in ones and the ones the person added."""
from __future__ import annotations

import urllib.parse

from .models import Registry, ServiceEntry

# Services offered as presets and looked for by "Suggest from history".
# (name, start URL, hosts). A host starting with "." matches any subdomain.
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
    ("YouTube Studio", "https://studio.youtube.com/", ["studio.youtube.com"]),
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
    # A Confluence site lives at <site>.atlassian.net/wiki, on the host Jira uses too. History is
    # matched by host, so those visits count for Atlassian and Confluence is only offered as a preset.
    ("Confluence", "https://home.atlassian.com/", []),
    ("ElevenLabs", "https://elevenlabs.io/app", ["elevenlabs.io"]),
    ("Hugging Face", "https://huggingface.co/", ["huggingface.co"]),
    ("Meta Business", "https://business.facebook.com/", ["business.facebook.com"]),
    ("Namecheap", "https://ap.www.namecheap.com/", ["ap.www.namecheap.com"]),
    ("GoDaddy", "https://account.godaddy.com/", ["account.godaddy.com", "dcc.godaddy.com"]),
    ("Twilio", "https://console.twilio.com/", ["console.twilio.com"]),
    ("Resend", "https://resend.com/", ["resend.com"]),
]


def all_services(data: Registry) -> list[ServiceEntry]:
    """Built-in services, then the ones added in the dashboard."""
    own = [(s["name"], s["url"], [urllib.parse.urlsplit(s["url"]).hostname or ""])
           for s in data["services"]]
    return BUILTIN_SERVICES + own
