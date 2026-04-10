from fastapi import FastAPI, Body, Query
from fastapi.responses import PlainTextResponse

app = FastAPI()

import logging

import os
import json
import base64

from session_store import get_thread_id
from ai_client import AiAgent, SpeechService
from whatsapp import WhatsappClient
from dotenv import load_dotenv
import asyncio
load_dotenv()

@app.get("/webhook")
async def webhook_verify(
    hub_mode: str = Query(alias="hub.mode"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
    hub_challenge: str = Query(alias="hub.challenge")
):
    """Verify webhook endpoint for WhatsApp Cloud API"""
    verify_token = os.getenv("FB_VERIFY_TOKEN", "your_verify_token")
    print(hub_mode, hub_verify_token, hub_challenge, verify_token)
    if hub_mode == "subscribe" and hub_verify_token == verify_token:
        logging.info("Webhook verified successfully")
        return PlainTextResponse(content=hub_challenge)
    else:
        logging.warning("Webhook verification failed")
        return PlainTextResponse(content="Forbidden", status_code=403)

async def process_whatsapp_message(body: dict):
    try:
        if body.get("object") == 'whatsapp_business_account':
            change = body["entry"][0]["changes"][0]
            if change["field"] == "messages" and change["value"].get("messages"):
                logging.info(f"Received webhook: {json.dumps(body)}")
                # Process the WhatsApp webhook event
                recipient = change["value"]["contacts"][0]["wa_id"]
                
                agent = AiAgent(os.getenv("AZURE_FOUNDRY_PROJECT_ENDPOINT"))
                agent_name = os.getenv("AZURE_FOUNDRY_AGENT_NAME")
                message = change["value"]["messages"][0]
                wa_client = WhatsappClient(access_token=os.getenv("FB_GRAPH_API_TOKEN"), phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID"))

                if message["type"] == "audio":
                    # Process Audio
                    media_id = message["audio"]["id"]
                    media_bytes = await wa_client.download_media(media_id)
                    media_mime_type = message["audio"].get("mime_type")
                    speech = SpeechService(
                        subscription_key=os.getenv("AZURE_SPEECH_KEY"),
                        endpoint=os.getenv("AZURE_SPEECH_ENDPOINT")
                    )
                    logging.info(f"Received audio media of {len(media_bytes)} bytes type {media_mime_type}")
                    await wa_client.debug_text(recipient, f"Received audio media of {len(media_bytes)} bytes type {media_mime_type}, processing...")
                    input_text = speech.recognize(media_bytes)
                    await wa_client.debug_text(recipient, f"You said: \n\n{input_text}")
                if message["type"] == "image":
                    # Process Image
                    media_id = message["image"]["id"]
                    media_caption = message["image"].get("caption", "")
                    media_mime_type = message["image"].get("mime_type", "image/jpeg")
                    media_bytes = await wa_client.download_media(media_id)
                    media_b64 = base64.b64encode(media_bytes).decode("utf-8")
                    logging.info(f"Received image media of {len(media_bytes)} bytes")
                    await wa_client.debug_text(recipient, f"Received image media of {len(media_bytes)} bytes, processing...")
                    input_text = await agent.completion(
                        model=os.getenv("AZURE_OPENAI_MODEL"),
                        system_prompt=os.getenv("AZURE_OPENAI_INSTRUCTION"),
                        user_prompt=[
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url":  f"data:{media_mime_type};base64,{media_b64}"
                                }
                            },
                            {
                                "type": "text",
                                "text": media_caption
                            }
                        ],
                        response_format="text"
                    )
                    await wa_client.debug_text(recipient, f"Image Description from LLM: \n\n{input_text}")
                if message["type"] == "text":
                    input_text = message["text"]["body"]
                    
                res = await agent.chat(
                    agent_name=agent_name, 
                    channel="whatsapp", 
                    channel_id=recipient,
                    prompt=input_text
                )
                await wa_client.send_text(recipient, res)
    except Exception as e:
        logging.error(f"Error processing WhatsApp message: {e}")
        await wa_client.debug_text(recipient, f"Error processing: {e}, {e.__traceback__}")
        

@app.post("/webhook")
async def webhook_post(body: dict = Body()):
    try:
        print('Python HTTP trigger function processed a request.')
        
        asyncio.create_task(process_whatsapp_message(body))

        return {"success": True}
    except Exception as e:
        logging.error(f"Error processing webhook: {e}")
        return {"success": False, "message": str(e)}

@app.get("/health")
def health_check():
    return {"success": True}