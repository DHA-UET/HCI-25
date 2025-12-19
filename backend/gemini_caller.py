from google import genai
from google.genai import types
import time
import mimetypes
from urllib.parse import urlparse
import requests
import filetype

class GeminiCaller:
  def __init__(self, keys:list[str], model:str, rpm:int=1):
    self.clients = [genai.Client(api_key=key) for key in keys]
    self.model = model
    self.rpm = rpm * len(self.clients)
    self.cidx = 0
    self.last_call_time = 0

  def _rate_limit_wait(self):
    time_since_last_call = time.time() - self.last_call_time
    if time_since_last_call < 60 / self.rpm:
      time.sleep(60 / self.rpm - time_since_last_call)

  def _get_client_and_update_index(self):
    client = self.clients[self.cidx]
    self.cidx = (self.cidx + 1) % len(self.clients)
    self.last_call_time = time.time()
    return client

  def call(self, contents:list, output_struct={ "type": "string" }):
    self._rate_limit_wait()
    client = self._get_client_and_update_index()

    try:
      response = client.models.generate_content(
        model=self.model,
        contents=contents,
        config={
          'response_mime_type': 'application/json',
          'response_schema': output_struct
        }
      )
      return response.parsed, None
    except Exception as e:
      print(f"Error calling Gemini API: {e}")
      return None, e

  def call_web_search(self, contents:list):
    self._rate_limit_wait()
    client = self._get_client_and_update_index()

    search_config = {
      'tools': [{'google_search': {}}]
    }

    try:
      response = client.models.generate_content(
        model=self.model,
        contents=contents,
        config=search_config
      )
      return response.text, None
    except Exception as e:
      print(f"Error calling Gemini API with web search: {e}")
      return None, e

  def calculate_token(self, contents:list=[]):
    client = self.clients[self.cidx]
    # self.cidx = (self.cidx + 1) % len(self.clients)
    # self.last_call_time = time.time()
    token_resp = client.models.count_tokens(
        model=self.model,
        contents=contents
    )
    return token_resp.total_tokens

  def call_with_files(self, prompt_text: str, file_paths: list[str], output_struct={ "type": "string" }):
    file_parts = []

    try:
        for path in file_paths:
            parsed = urlparse(path)
            is_url = parsed.scheme in ("http", "https")

            if is_url:
                try:
                    response = requests.get(path, timeout=15)
                    response.raise_for_status()
                    file_data = response.content
                    kind = filetype.guess(file_data)
                    if kind:
                          mime_type = kind.mime
                    if mime_type is None:
                        mime_type, _ = mimetypes.guess_type(path)
                    
                    if path.endswith('.webm'):
                        mime_type = 'audio/webm'    
                    
                    if mime_type is None:
                        mime_type = "application/octet-stream"
                    print(mime_type)

                except Exception as e:
                    print(f"Lỗi khi tải file từ URL {path}: {e}")
                    return None, e

            else:
                mime_type, _ = mimetypes.guess_type(path)
                if mime_type is None:
                    mime_type = 'application/octet-stream'
                    print(f"Cảnh báo: Không thể đoán MIME type cho {path}. Sử dụng 'application/octet-stream'.")

                with open(path, 'rb') as f:
                    file_data = f.read()

            file_parts.append(
                types.Part.from_bytes(
                    data=file_data,
                    mime_type=mime_type
                )
            )

        contents = [prompt_text] + file_parts
        return self.call(contents=contents, output_struct=output_struct)

    except FileNotFoundError as e:
        print(f"Lỗi: Không tìm thấy tệp {e.filename}")
        return None, e
    except Exception as e:
        print(f"Lỗi trong quá trình xử lý tệp: {e}")
        return None, e
      
