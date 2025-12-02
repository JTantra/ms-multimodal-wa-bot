sessions = {}

def get_thread_id(channel: str, channel_id: str):
  return sessions.get(f"{channel}:{channel_id}")

def set_thread_id(channel: str, channel_id: str, thread_id: str):
  sessions[f"{channel}:{channel_id}"] = thread_id