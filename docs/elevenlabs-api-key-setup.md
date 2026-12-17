# Create an ElevenLabs API key for Vyapaar AI Collections

Open [ElevenLabs API Keys](https://elevenlabs.io/app/developers/api-keys) and sign in to the account/workspace containing the Kartikey Collection agent. Alternatively, open Developers in the left sidebar, then API Keys.[1]

Create a key and name it `Vyapaar AI Collections`. Keep key restrictions enabled and allow the agent/Conversational AI capabilities needed for agent lookup, conversation details and native Twilio outbound calling. Permission labels can vary; if the options are unclear, share a screenshot of the permissions screen without any key value. You can set a credit quota to control usage.[1] [2]

Copy the full key immediately after creation. ElevenLabs only shows the complete key when it is first created; later it shows the name and last four characters.[1]

Open `D:/AndroidStudio/AndroidStudioProjects/manaus/backend/.env` locally and fill the Collection-specific line:

```dotenv
ELEVENLABS_COLLECTION_API_KEY=PASTE_YOUR_NEW_KEY_HERE
```

The value above is a placeholder, not a working credential. Do not put the key in Kotlin, the APK, GitHub, a screenshot or chat. Do not replace `ELEVENLABS_AGENT_ID`, which belongs to the separate Boss Agent. Save the file and restart the backend to load the new setting.

Tell Manus when the key has been saved. The project has a read-only diagnostic, `python backend/scripts/check_collection_provider.py`, which checks agent and phone-number access without placing calls or changing the agent. Creating a key alone does not complete outbound calling: the imported Twilio phone-number ID and the authenticated Collection server tools still need configuration.

## References

[1]: https://elevenlabs.io/docs/help-center/technical/how-do-i-authorize-myself-using-an-api-key "ElevenLabs API key creation and restrictions"
[2]: https://elevenlabs.io/docs/api-reference/authentication "ElevenLabs API authentication and security"
