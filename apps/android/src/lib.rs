use std::fs;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use reqwest::blocking::{Client, Response};
use reqwest::header::AUTHORIZATION;
use serde::{Deserialize, Serialize};
use slint::{ModelRc, SharedString, VecModel, Weak};

slint::include_modules!();

#[derive(Clone, Serialize, Deserialize)]
struct ServerConfig {
    origin: String,
    token: String,
}

struct AppState {
    config: Mutex<Option<ServerConfig>>,
    conversations: Mutex<Vec<LocalConversation>>,
    active_conversation: Mutex<Option<String>>,
    sending: Mutex<bool>,
    storage_error: Mutex<Option<String>>,
    config_path: PathBuf,
    conversations_path: PathBuf,
}

#[derive(Clone, Serialize, Deserialize)]
struct ChatMessage {
    role: String,
    content: String,
}

#[derive(Clone, Serialize, Deserialize)]
struct LocalConversation {
    id: String,
    title: String,
    messages: Vec<ChatMessage>,
}

#[derive(Deserialize)]
struct StreamEvent {
    #[serde(rename = "type")]
    kind: String,
    #[serde(default)]
    text: String,
    #[serde(default)]
    label: String,
    #[serde(default)]
    message: String,
}

fn client() -> Result<Client, String> {
    Client::builder()
        .connect_timeout(Duration::from_secs(15))
        .timeout(Duration::from_secs(600))
        .build()
        .map_err(|error| format!("Could not initialize HTTPS client: {error}"))
}

fn validate_config(origin: &str, token: &str) -> Result<ServerConfig, String> {
    let parsed = url::Url::parse(origin.trim())
        .map_err(|_| "Enter a valid HTTPS server URL.".to_string())?;
    if parsed.scheme() != "https"
        || parsed.host_str().is_none()
        || parsed.path() != "/"
        || parsed.query().is_some()
        || parsed.fragment().is_some()
        || !parsed.username().is_empty()
        || parsed.password().is_some()
    {
        return Err("Use an HTTPS server origin without a path, query, or credentials.".into());
    }
    let token = token.trim();
    if token.len() < 32 {
        return Err("The access token must contain at least 32 characters.".into());
    }
    Ok(ServerConfig {
        origin: parsed.origin().ascii_serialization(),
        token: token.to_owned(),
    })
}

fn api_request(
    config: &ServerConfig,
    path: &str,
) -> Result<reqwest::blocking::RequestBuilder, String> {
    let client = client()?;
    Ok(client
        .get(format!("{}{}", config.origin, path))
        .header(AUTHORIZATION, format!("Bearer {}", config.token)))
}

fn post_request(
    config: &ServerConfig,
    path: &str,
) -> Result<reqwest::blocking::RequestBuilder, String> {
    let client = client()?;
    Ok(client
        .post(format!("{}{}", config.origin, path))
        .header(AUTHORIZATION, format!("Bearer {}", config.token)))
}

fn response_error(response: Response) -> String {
    let status = response.status();
    let body = response.text().unwrap_or_default();
    let detail = serde_json::from_str::<serde_json::Value>(&body)
        .ok()
        .and_then(|value| {
            value
                .get("detail")
                .and_then(|detail| detail.as_str())
                .map(str::to_owned)
        })
        .unwrap_or(body);
    if detail.is_empty() {
        format!("Cloud server returned HTTP {status}.")
    } else {
        format!("Cloud server returned HTTP {status}: {detail}")
    }
}

fn save_config(path: &Path, config: &ServerConfig) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)
            .map_err(|error| format!("Could not create app data folder: {error}"))?;
    }
    let temporary = path.with_extension("tmp");
    let encoded = serde_json::to_vec(config).map_err(|error| error.to_string())?;
    fs::write(&temporary, encoded)
        .map_err(|error| format!("Could not save connection settings: {error}"))?;
    fs::rename(&temporary, path)
        .map_err(|error| format!("Could not save connection settings: {error}"))
}

fn new_conversation_id() -> String {
    let time = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|value| value.as_nanos())
        .unwrap_or_default();
    format!("{time:032x}")
}

fn persist_conversations(state: &AppState) -> Result<(), String> {
    ensure_storage_available(state)?;
    if let Some(parent) = state.conversations_path.parent() {
        fs::create_dir_all(parent)
            .map_err(|error| format!("Could not create private chat storage: {error}"))?;
    }
    let conversations = state
        .conversations
        .lock()
        .map_err(|_| "On-device chat list is unavailable.".to_string())?;
    let temporary = state.conversations_path.with_extension("tmp");
    let encoded = serde_json::to_vec(&*conversations)
        .map_err(|error| format!("Could not encode on-device chats: {error}"))?;
    fs::write(&temporary, encoded)
        .map_err(|error| format!("Could not save on-device chats: {error}"))?;
    fs::rename(&temporary, &state.conversations_path)
        .map_err(|error| format!("Could not save on-device chats: {error}"))
}

fn ensure_storage_available(state: &AppState) -> Result<(), String> {
    let storage_error = state
        .storage_error
        .lock()
        .map_err(|_| "On-device chat storage is unavailable.".to_string())?;
    match storage_error.as_ref() {
        Some(error) => Err(error.clone()),
        None => Ok(()),
    }
}

fn get_config(state: &AppState) -> Result<ServerConfig, String> {
    state
        .config
        .lock()
        .map_err(|_| "Connection settings are unavailable.".to_string())?
        .clone()
        .ok_or_else(|| "Connect to your Cloud inference service first.".to_string())
}

fn ui_status(ui: &Weak<MainWindow>, status: impl Into<String>) {
    let status = SharedString::from(status.into());
    let weak = ui.clone();
    let _ = slint::invoke_from_event_loop(move || {
        if let Some(ui) = weak.upgrade() {
            ui.set_status(status);
        }
    });
}

fn ui_transcript(ui: &Weak<MainWindow>, transcript: String) {
    let transcript = SharedString::from(transcript);
    let weak = ui.clone();
    let _ = slint::invoke_from_event_loop(move || {
        if let Some(ui) = weak.upgrade() {
            ui.set_transcript(transcript);
        }
    });
}

fn load_conversations(ui: Weak<MainWindow>, state: Arc<AppState>) {
    let result = state
        .conversations
        .lock()
        .map(|conversations| {
            conversations
                .iter()
                .map(|chat| SharedString::from(chat.title.as_str()))
                .collect::<Vec<_>>()
        })
        .map_err(|_| "On-device chat list is unavailable.".to_string());
    match result {
        Ok(titles) => {
            let _ = slint::invoke_from_event_loop(move || {
                if let Some(ui) = ui.upgrade() {
                    ui.set_conversation_titles(ModelRc::new(VecModel::from(titles)));
                    let status = ensure_storage_available(&state)
                        .err()
                        .unwrap_or_else(|| "Chats are stored on this device.".into());
                    ui.set_status(status.into());
                }
            });
        }
        Err(error) => ui_status(&ui, error),
    }
}

fn connect(ui: Weak<MainWindow>, state: Arc<AppState>, origin: String, token: String) {
    ui_status(&ui, "Connecting securely to Cloud inference…");
    thread::spawn(move || {
        let result = (|| {
            let config = validate_config(&origin, &token)?;
            let response = api_request(&config, "/api/config")?
                .send()
                .map_err(|error| format!("Could not reach Cloud: {error}"))?;
            if !response.status().is_success() {
                return Err(response_error(response));
            }
            let _: serde_json::Value = response
                .json()
                .map_err(|error| format!("Cloud returned an invalid response: {error}"))?;
            save_config(&state.config_path, &config)?;
            *state
                .config
                .lock()
                .map_err(|_| "Connection settings are unavailable.".to_string())? = Some(config);
            Ok(())
        })();

        match result {
            Ok(()) => {
                let weak = ui.clone();
                let _ = slint::invoke_from_event_loop(move || {
                    if let Some(ui) = weak.upgrade() {
                        ui.set_connected(true);
                        ui.set_status("Connected. Chat history remains on this device.".into());
                    }
                });
                load_conversations(ui, state);
            }
            Err(error) => ui_status(&ui, error),
        }
    });
}

fn create_conversation(ui: Weak<MainWindow>, state: Arc<AppState>) {
    if let Err(error) = ensure_storage_available(&state) {
        ui_status(&ui, error);
        return;
    }
    let conversation = LocalConversation {
        id: new_conversation_id(),
        title: "New chat".into(),
        messages: Vec::new(),
    };
    let result: Result<(), String> = (|| {
        state
            .conversations
            .lock()
            .map_err(|_| "On-device chat list is unavailable.".to_string())?
            .insert(0, conversation.clone());
        persist_conversations(&state)?;
        *state
            .active_conversation
            .lock()
            .map_err(|_| "Active chat is unavailable.".to_string())? = Some(conversation.id);
        Ok(())
    })();
    match result {
        Ok(()) => {
            ui_transcript(&ui, String::new());
            load_conversations(ui, state);
        }
        Err(error) => ui_status(&ui, error),
    }
}

fn select_conversation(ui: Weak<MainWindow>, state: Arc<AppState>, index: usize) {
    let conversation = state
        .conversations
        .lock()
        .ok()
        .and_then(|chats| chats.get(index).cloned());
    let Some(conversation) = conversation else {
        ui_status(
            &ui,
            "That chat is no longer available. Refresh and try again.",
        );
        return;
    };
    let transcript = conversation
        .messages
        .iter()
        .map(|message| {
            let speaker = if message.role == "assistant" {
                "Cloud"
            } else {
                "You"
            };
            format!("{speaker}: {}", message.content)
        })
        .collect::<Vec<_>>()
        .join("\n\n");
    if let Ok(mut active) = state.active_conversation.lock() {
        *active = Some(conversation.id);
    }
    ui_transcript(&ui, transcript);
    ui_status(&ui, "Chat ready. Stored on this device.");
}

fn send_message(ui: Weak<MainWindow>, state: Arc<AppState>, message: String) {
    let message = message.trim().to_owned();
    if message.is_empty() {
        ui_status(&ui, "Write a message first.");
        return;
    }
    if let Err(error) = ensure_storage_available(&state) {
        ui_status(&ui, error);
        return;
    }
    if let Err(error) = get_config(&state) {
        ui_status(&ui, error);
        return;
    }
    let Ok(mut sending) = state.sending.lock() else {
        ui_status(&ui, "Chat request state is unavailable.");
        return;
    };
    if *sending {
        ui_status(&ui, "Wait for the current response to finish first.");
        return;
    }
    *sending = true;
    drop(sending);

    let conversation_id = match state.active_conversation.lock() {
        Ok(active) => active.clone(),
        Err(_) => {
            ui_status(&ui, "Active chat is unavailable.");
            return;
        }
    }
    .unwrap_or_else(new_conversation_id);
    let outbound: Result<Vec<ChatMessage>, String> = (|| {
        let mut chats = state
            .conversations
            .lock()
            .map_err(|_| "On-device chat list is unavailable.".to_string())?;
        let index = chats
            .iter()
            .position(|chat| chat.id == conversation_id)
            .unwrap_or_else(|| {
                chats.insert(
                    0,
                    LocalConversation {
                        id: conversation_id.clone(),
                        title: "New chat".into(),
                        messages: Vec::new(),
                    },
                );
                0
            });
        let chat = &mut chats[index];
        if chat.messages.is_empty() {
            chat.title = message.chars().take(58).collect::<String>();
        }
        chat.messages.push(ChatMessage {
            role: "user".into(),
            content: message,
        });
        let messages = chat
            .messages
            .iter()
            .rev()
            .take(26)
            .cloned()
            .collect::<Vec<_>>()
            .into_iter()
            .rev()
            .collect::<Vec<_>>();
        drop(chats);
        *state
            .active_conversation
            .lock()
            .map_err(|_| "Active chat is unavailable.".to_string())? =
            Some(conversation_id.clone());
        persist_conversations(&state)?;
        Ok(messages)
    })();
    let messages = match outbound {
        Ok(messages) => messages,
        Err(error) => {
            if let Ok(mut sending) = state.sending.lock() {
                *sending = false;
            }
            ui_status(&ui, error);
            return;
        }
    };
    let mut transcript = messages
        .iter()
        .map(|message| {
            let speaker = if message.role == "assistant" {
                "Cloud"
            } else {
                "You"
            };
            format!("{speaker}: {}", message.content)
        })
        .collect::<Vec<_>>()
        .join("\n\n");
    transcript.push_str("\n\nCloud: ");
    ui_transcript(&ui, transcript.clone());
    ui_status(&ui, "Generating. Chat history is stored on this device.");

    thread::spawn(move || {
        let result = (|| {
            let config = get_config(&state)?;
            let response = post_request(&config, "/api/mobile/chat")?
                .json(&serde_json::json!({"messages": messages}))
                .send()
                .map_err(|error| format!("Could not send message: {error}"))?;
            if !response.status().is_success() {
                return Err(response_error(response));
            }

            read_stream(response, &ui, &mut transcript)?;
            if let Some(reply) = transcript
                .rsplit_once("\n\nCloud: ")
                .map(|(_, reply)| reply)
                && !reply.trim().is_empty()
            {
                let mut chats = state
                    .conversations
                    .lock()
                    .map_err(|_| "On-device chat list is unavailable.".to_string())?;
                if let Some(chat) = chats.iter_mut().find(|chat| chat.id == conversation_id) {
                    chat.messages.push(ChatMessage {
                        role: "assistant".into(),
                        content: reply.to_owned(),
                    });
                }
                drop(chats);
                persist_conversations(&state)?;
            }
            load_conversations(ui.clone(), Arc::clone(&state));
            Ok(())
        })();

        if let Ok(mut sending) = state.sending.lock() {
            *sending = false;
        }

        if let Err(error) = result {
            ui_status(&ui, error);
        } else {
            ui_status(&ui, "Response complete. Chat history is on this device.");
        }
    });
}

fn read_stream(
    response: Response,
    ui: &Weak<MainWindow>,
    transcript: &mut String,
) -> Result<(), String> {
    let mut reader = BufReader::new(response);
    let mut line = String::new();
    loop {
        line.clear();
        let count = reader
            .read_line(&mut line)
            .map_err(|error| format!("Response stream failed: {error}"))?;
        if count == 0 {
            break;
        }
        let Some(data) = line.strip_prefix("data:") else {
            continue;
        };
        let event = serde_json::from_str::<StreamEvent>(data.trim())
            .map_err(|error| format!("Cloud sent an invalid response event: {error}"))?;
        match event.kind.as_str() {
            "token" => {
                transcript.push_str(&event.text);
                ui_transcript(ui, transcript.clone());
            }
            "status" => ui_status(ui, event.label),
            "error" => return Err(event.message),
            _ => {}
        }
    }
    Ok(())
}

fn launch(config_dir: PathBuf) -> Result<(), slint::PlatformError> {
    let ui = MainWindow::new()?;
    let state = Arc::new(AppState {
        config: Mutex::new(None),
        conversations: Mutex::new(Vec::new()),
        active_conversation: Mutex::new(None),
        sending: Mutex::new(false),
        storage_error: Mutex::new(None),
        config_path: config_dir.join("connection.json"),
        conversations_path: config_dir.join("conversations.json"),
    });

    match fs::read(&state.conversations_path) {
        Ok(bytes) => match serde_json::from_slice::<Vec<LocalConversation>>(&bytes) {
            Ok(conversations) => {
                if let Ok(mut saved) = state.conversations.lock() {
                    *saved = conversations;
                }
            }
            Err(_) => {
                if let Ok(mut error) = state.storage_error.lock() {
                    *error = Some(
                        "Saved chats could not be read. Chat storage is locked to protect the existing file."
                            .into(),
                    );
                }
            }
        },
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
        Err(_) => {
            if let Ok(mut storage_error) = state.storage_error.lock() {
                *storage_error = Some(
                    "Saved chats could not be opened. Chat storage is locked to protect existing data."
                        .into(),
                );
            }
        }
    }
    if let Ok(conversations) = state.conversations.lock() {
        let titles = conversations
            .iter()
            .map(|chat| SharedString::from(chat.title.as_str()))
            .collect::<Vec<_>>();
        ui.set_conversation_titles(ModelRc::new(VecModel::from(titles)));
        ui.set_connected(true);
        ui.set_status(
            "Chat history is on this device. Connect an inference service in Settings to send a prompt."
                .into(),
        );
    }

    {
        let weak = ui.as_weak();
        let state = Arc::clone(&state);
        ui.on_connect_request(move |origin, token| {
            connect(
                weak.clone(),
                Arc::clone(&state),
                origin.to_string(),
                token.to_string(),
            );
        });
    }
    {
        let weak = ui.as_weak();
        let state = Arc::clone(&state);
        ui.on_new_chat_request(move || create_conversation(weak.clone(), Arc::clone(&state)));
    }
    {
        let weak = ui.as_weak();
        let state = Arc::clone(&state);
        ui.on_refresh_chats_request(move || load_conversations(weak.clone(), Arc::clone(&state)));
    }
    {
        let weak = ui.as_weak();
        let state = Arc::clone(&state);
        ui.on_conversation_selected(move |index| {
            select_conversation(weak.clone(), Arc::clone(&state), index as usize);
        });
    }
    {
        let weak = ui.as_weak();
        let state = Arc::clone(&state);
        ui.on_send_request(move |message| {
            send_message(weak.clone(), Arc::clone(&state), message.to_string());
        });
    }
    {
        let weak = ui.as_weak();
        ui.on_settings_request(move || {
            if let Some(ui) = weak.upgrade() {
                ui.set_connected(false);
                ui.set_status("Update the HTTPS inference URL or access token.".into());
            }
        });
    }

    if let Ok(bytes) = fs::read(&state.config_path) {
        if let Ok(saved) = serde_json::from_slice::<ServerConfig>(&bytes) {
            ui.set_server_url(saved.origin.clone().into());
            ui.set_access_token(saved.token.clone().into());
            connect(ui.as_weak(), Arc::clone(&state), saved.origin, saved.token);
        }
    }

    ui.run()
}

#[cfg(target_os = "android")]
#[unsafe(no_mangle)]
fn android_main(app: slint::android::AndroidApp) {
    if let Err(error) = slint::android::init(app.clone()) {
        eprintln!("Could not initialize Slint on Android: {error}");
        return;
    }
    let Some(data_dir) = app.internal_data_path() else {
        eprintln!("Android did not provide private app storage.");
        return;
    };
    if let Err(error) = launch(data_dir) {
        eprintln!("Cloud stopped: {error}");
    }
}
