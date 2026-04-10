from http import client
from pydantic import BaseModel
import requests
import json
import os

# class WhatsAppProfile(BaseModel):
#     name: str

# class WhatsAppContact(BaseModel):
#     profile: WhatsAppProfile
#     wa_id: str

# class InboundWhatsAppWebhookValue(BaseModel):
#     messaging_product: str
#     metadata: {
#       display_phone_number: string;
#       phone_number_id: string;
#     }
#     # statuses?: [];
#     contacts: WhatsAppContact[]
#     messages: InboundWhatsAppMessage[];

# class InboundWhatsAppWebhookEntry(BaseModel):
#     field: str
#     value: {
#     messaging_product: "whatsapp";
#     metadata: {
#       display_phone_number: string;
#       phone_number_id: string;
#     };
#     statuses?: [];
#     contacts: WhatsAppContact[];
#     messages: InboundWhatsAppMessage[];
#   };

# class InboundWhatsAppWebhook(BaseModel):
#     object: str
#     entry: InboundWhatsAppWebhookEntry[]


class WhatsappClient:
    def __init__(
        self, access_token: str, phone_number_id: str, api_version: str = "v22.0"
    ):
        self.api_version = api_version
        self.access_token = access_token
        self.phone_number_id = phone_number_id

    async def send_text(self, to: str, text: str):
        response = requests.post(
            f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages",
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to,
                "type": "text",
                "text": {"body": text},
            },
        )

        # Print the status and reason of the response
        print(response.status_code, response.reason)

        # Read the response body
        data = response.json()
        print(data)

        return data
    
    async def debug_text(self, to: str, text: str):
        if os.getenv("WHATSAPP_DEBUG", "false").lower() == "true":
            await self.send_text(to, f"=====DEBUG TEXT=====\n\n{text}")
    
    async def download_media(self, media_id: str) -> bytes:
        # Step 1: Get the media URL
        media_url_response = requests.get(
            f"https://graph.facebook.com/{self.api_version}/{media_id}",
            headers={
                "Authorization": f"Bearer {self.access_token}",
            },
        )
        media_url_data = media_url_response.json()
        media_url = media_url_data.get("url")

        if not media_url:
            print("Failed to get media URL")
            return None

        # Step 2: Download the media content
        media_content_response = requests.get(
            media_url,
            headers={
                "Authorization": f"Bearer {self.access_token}",
            },
        )

        if media_content_response.status_code == 200:
            return media_content_response.content
        else:
            print("Failed to download media content")
            return None
