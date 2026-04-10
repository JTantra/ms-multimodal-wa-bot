from azure.identity.aio import DefaultAzureCredential
from azure.ai.projects.aio import AIProjectClient

# from azure.ai.agents import AgentsClient
# from azure.ai.agents.models import ListSortOrder, MessageTextContent

import azure.cognitiveservices.speech as speechsdk
# from ffmpeg import FFmpeg

# from azure.ai.projects.models import (
#     EvaluatorIds,
#     AgentEvaluationSamplingConfiguration,
#     EvaluatorConfiguration,
#     AgentEvaluationRequest,
# )
# from azure.monitor.opentelemetry import configure_azure_monitor
# from opentelemetry import trace

import time

import session_store


class AiAgent:
    def __init__(self, project_endpoint: str):
        self.project_endpoint = project_endpoint
        self.credential = DefaultAzureCredential()
        self.client = None

    async def chat(self, agent_name: str, channel: str, channel_id: str, prompt: str):
        async with AIProjectClient(
            endpoint=self.project_endpoint, credential=self.credential
        ) as project_client:
            openai_client = project_client.get_openai_client()

            conversation_id = session_store.get_thread_id(channel, channel_id)

            if not conversation_id:
                conversation = await openai_client.conversations.create(
                    items=[{"type": "message", "role": "user", "content": prompt}],
                )
                conversation_id = conversation.id
                print(f"Created conversation, ID: {conversation_id}")
                session_store.set_thread_id(channel, channel_id, conversation_id)
            else:
                await openai_client.conversations.items.create(
                    conversation_id=conversation_id,
                    items=[{"type": "message", "role": "user", "content": prompt}],
                )

            response = await openai_client.responses.create(
                conversation=conversation_id,
                extra_body={"agent": {"name": agent_name, "type": "agent_reference"}},
                input="",
            )

            print(f"agent: {response.output_text}")
            return response.output_text

    async def completion(
        self,
        model: str,
        system_prompt: str,
        user_prompt: list,
        response_format,
        schema=None,
    ) -> str:
        try:
            async with AIProjectClient(
                endpoint=self.project_endpoint, credential=self.credential
            ) as project_client:
                openai_client = project_client.get_openai_client()
                response = await openai_client.chat.completions.create(
                    model=model,
                    response_format={
                        "type": response_format
                        # "json_schema": schema
                    },
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": user_prompt,
                        },
                    ],
                    # temperature=0.01,
                )

            print("usage", response.usage)
            return response.choices[0].message.content
        except Exception as e:
            print(f"Error during chat completion: {e}")
            raise e

    # async def chat(
    #     self, agent_id: str, thread_id: str, prompt: str, evaluate: bool = False
    # ):
    #     client = AgentsClient(
    #         endpoint=self.project_endpoint,
    #         credential=DefaultAzureCredential()
    #     )
    #     with client:
    #         if not thread_id:
    #             thread_id = (await client.threads.create()).id
    #             print(f"Created thread, thread ID: {thread_id}")

    #         message = await client.messages.create(thread_id=thread_id, role="user", content=prompt)
    #         print(f"Created message, message ID: {message.id}")

    #         # [START create_run]
    #         run = await client.runs.create(thread_id=thread_id, agent_id=agent_id)

    #         # Poll the run as long as run status is queued or in progress
    #         while run.status in ["queued", "in_progress", "requires_action"]:
    #             # Wait for a second
    #             time.sleep(1)
    #             run = await client.runs.get(thread_id=thread_id, run_id=run.id)
    #             # [END create_run]
    #             print(f"Run status: {run.status}")

    #         print("Deleted agent")

    #         # [START list_messages]
    #         messages = await client.messages.list(thread_id=thread_id, order=ListSortOrder.ASCENDING)

    #         print(messages)
    #         # The messages are following in the reverse order,
    #         # we will iterate them and output only text contents.
    #         last = messages.data[-1]
    #         last_message_content = last.content[-1]
    #         return last_message_content.text.value

    #         # for data_point in messages.data:
    #         #     last_message_content = data_point.content[-1]
    #         #     if isinstance(last_message_content, MessageTextContent):
    #         #         return last_message_content.text.value


class SpeechService:
    def __init__(self, subscription_key: str, endpoint: str):
        self.subscription_key = subscription_key
        self.endpoint = endpoint

    def _ogg_to_wav(self, ogg_bytes: bytes) -> bytes:
        import subprocess
        
        ffmpeg_cmd = [
            "ffmpeg",
            "-y",
            "-f", "ogg",
            "-i", "pipe:0",
            "-f", "wav",
            "-acodec", "pcm_s16le",
            "-ac", "1",
            "-ar", "16000",
            "pipe:1"
        ]
        
        proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        wav_bytes, stderr = proc.communicate(input=ogg_bytes)
        
        if proc.returncode != 0:
            error_msg = stderr.decode('utf-8', errors='ignore')
            raise RuntimeError(f"FFmpeg failed to transcode audio: {error_msg}")
        
        return wav_bytes

    def _audio_from_bytes(
        self, audio_bytes: bytes
    ) -> speechsdk.audio.AudioConfig:
        stream_format = speechsdk.audio.AudioStreamFormat(samples_per_second=16000, bits_per_sample=16, channels=1)
        wav_bytes = self._ogg_to_wav(audio_bytes)
        audio_stream = speechsdk.audio.PushAudioInputStream(stream_format=stream_format)
        audio_stream.write(wav_bytes)
        audio_stream.close()
        audio_config = speechsdk.audio.AudioConfig(stream=audio_stream)
        return audio_config

    def recognize(self, audio_bytes: bytes):
        speech_config = speechsdk.SpeechConfig(
            subscription=self.subscription_key, endpoint=self.endpoint
        )
        speech_config.speech_recognition_language = "en-US"
        auto_detect_source_language_config = speechsdk.languageconfig.AutoDetectSourceLanguageConfig(
            languages=["en-US", "id-ID"])

        speech_recognizer = speechsdk.SpeechRecognizer(
            speech_config=speech_config,
            auto_detect_source_language_config=auto_detect_source_language_config,
            audio_config=self._audio_from_bytes(audio_bytes),
        )

        speech_recognition_result = speech_recognizer.recognize_once_async().get()

        if speech_recognition_result.reason == speechsdk.ResultReason.RecognizedSpeech:
            detected_language = speech_recognition_result.properties.get(
                speechsdk.PropertyId.SpeechServiceConnection_AutoDetectSourceLanguageResult
            )
            print(f"Detected language: {detected_language}")
            print("Recognized: {}".format(speech_recognition_result.text))
            return speech_recognition_result.text
        elif speech_recognition_result.reason == speechsdk.ResultReason.NoMatch:
            print(
                "No speech could be recognized: {}".format(
                    speech_recognition_result.no_match_details
                )
            )
            return "No speech could be recognized: {}".format(
                speech_recognition_result.no_match_details
            )
        elif speech_recognition_result.reason == speechsdk.ResultReason.Canceled:
            cancellation_details = speech_recognition_result.cancellation_details
            print("Speech Recognition canceled: {}".format(cancellation_details.reason))
            if cancellation_details.reason == speechsdk.CancellationReason.Error:
                print("Error details: {}".format(cancellation_details.error_details))
                return "Error details: {}".format(cancellation_details.error_details)
            return "Speech Recognition canceled: {}".format(cancellation_details.reason)
