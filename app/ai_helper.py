"""
AI Helper Module
Centralized Gemini AI integration for the application.
"""
import os
from google import genai
from google.genai import types


def get_api_keys():
    """Get API keys from environment variables."""
    api_keys_str = os.environ.get("GEMINI_API_KEYS", "")
    api_keys = [k.strip() for k in api_keys_str.split(",") if k.strip()]
    
    if not api_keys:
        single_key = os.environ.get("GEMINI_API_KEY")
        if single_key:
            api_keys = [single_key]
    
    return api_keys


def generate_content(prompt, system_instruction=None, use_search=False, model="gemini-2.5-flash"):
    """
    Generate content using Gemini API with automatic key rotation.
    
    Args:
        prompt: The user prompt/message
        system_instruction: Optional system instruction for the AI
        use_search: Whether to enable Google Search tool
        model: The model to use (default: gemini-2.5-flash)
    
    Returns:
        dict: {'success': True, 'content': str} or {'success': False, 'error': str}
    """
    api_keys = get_api_keys()
    
    if not api_keys:
        return {'success': False, 'error': 'API Key not configured'}
    
    last_error = None
    
    for i, key in enumerate(api_keys):
        try:
            client = genai.Client(api_key=key)
            
            contents = [
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=prompt)],
                ),
            ]
            
            # Build config
            config_kwargs = {}
            
            if use_search:
                config_kwargs['tools'] = [
                    types.Tool(google_search=types.GoogleSearch())
                ]
            
            if system_instruction:
                config_kwargs['system_instruction'] = [
                    types.Part.from_text(text=system_instruction),
                ]
            
            generate_content_config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None
            
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=generate_content_config,
            )
            
            generated_text = response.text
            
            # Clean up markdown code blocks if present
            if generated_text.startswith("```html"):
                generated_text = generated_text[7:]
            if generated_text.startswith("```"):
                generated_text = generated_text[3:]
            if generated_text.endswith("```"):
                generated_text = generated_text[:-3]
            
            return {'success': True, 'content': generated_text.strip()}
            
        except Exception as e:
            error_str = str(e)
            print(f"AI Helper - Error with key index {i}: {error_str}")
            
            # Check for rate limit / quota errors
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                last_error = e
                print("AI Helper - Switching to next API key...")
                continue
            else:
                # Non-quota errors
                print(f"AI Helper - Non-quota error: {e}")
                return {'success': False, 'error': f"Error: {str(e)}"}
    
    # All keys exhausted
    print(f"AI Helper - All API keys exhausted. Last error: {last_error}")
    return {'success': False, 'error': "Maaf, sistem sedang sibuk. Silakan coba lagi nanti."}
