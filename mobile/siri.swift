
// Siri and Shortcuts: appended to AppDelegate.swift by prepare.mjs. Speaks the same websocket protocol as the
// web page, with the address and token the page saved (web/app.js, key "siri").
import AppIntents

@available(iOS 16.4, *)
struct CouchpadError: Error, CustomLocalizedStringResourceConvertible {
    let localizedStringResource: LocalizedStringResource
}

@available(iOS 16.4, *)
enum Couchpad {
    struct PC: Decodable {
        let hosts: [String]
        let token: String
    }

    // Signs in like the web page does, at the first saved address that answers.
    private static func session<T>(_ body: (URLSessionWebSocketTask) async throws -> T) async throws -> T {
        guard let saved = UserDefaults.standard.string(forKey: "CapacitorStorage.siri"),
              let pc = try? JSONDecoder().decode(PC.self, from: Data(saved.utf8)) else {
            throw CouchpadError(localizedStringResource: "Open Couchpad and pair with your PC first.")
        }
        for host in pc.hosts {
            guard let url = URL(string: "ws://\(host)/ws") else { continue }
            let ws = URLSession.shared.webSocketTask(with: URLRequest(url: url, timeoutInterval: 4))
            ws.resume()
            defer { ws.cancel(with: .goingAway, reason: nil) }
            let hello: [String: Any]
            do {
                hello = try await ask(ws, ["t": "hello", "token": pc.token], until: ["ok", "err"])
            } catch {
                continue // not reachable at this address, try the next one
            }
            guard hello["t"] as? String == "ok" else {
                throw CouchpadError(localizedStringResource: "Your PC no longer knows this phone. Pair again.")
            }
            return try await body(ws)
        }
        throw CouchpadError(localizedStringResource: "Could not reach your PC. Is it awake and on this Wi-Fi?")
    }

    // The PC does not answer a media key, so a ping afterwards proves it arrived and says if input is blocked.
    static func media(_ action: String, times: Int = 1) async throws {
        try await session { ws in
            for _ in 0..<times { try await send(ws, ["t": "media", "action": action]) }
            let pong = try await ask(ws, ["t": "ping"], until: ["pong"])
            if pong["locked"] != nil {
                throw CouchpadError(localizedStringResource: "Your PC is locked.")
            }
        }
    }

    // The PC's own buttons. Names and ids only: command text never reaches the phone.
    static func macros() async throws -> [MacroEntity] {
        try await session { ws in try await buttons(ws) }
    }

    static func run(macro id: String) async throws {
        try await session { ws in
            let done = try await ask(ws, ["t": "macro_run", "id": id, "confirm": true],
                                     until: ["macro_done", "macro_err"])
            guard done["ok"] as? Bool == true else {
                throw CouchpadError(localizedStringResource: "Your PC could not run it.")
            }
        }
    }

    private static func buttons(_ ws: URLSessionWebSocketTask) async throws -> [MacroEntity] {
        let list = try await ask(ws, ["t": "macros"], until: ["macros", "macro_err"])
        return (list["pages"] as? [[String: Any]] ?? [])
            .flatMap { $0["buttons"] as? [[String: Any]] ?? [] }
            .compactMap { b in
                guard let id = b["id"] as? String, let name = b["label"] as? String else { return nil }
                return MacroEntity(id: id, name: name, confirm: b["protected"] as? Bool ?? true)
            }
    }

    private static func send(_ ws: URLSessionWebSocketTask, _ message: [String: Any]) async throws {
        let data = try JSONSerialization.data(withJSONObject: message)
        try await ws.send(.string(String(decoding: data, as: UTF8.self)))
    }

    private static func ask(_ ws: URLSessionWebSocketTask, _ message: [String: Any],
                            until types: Set<String>) async throws -> [String: Any] {
        try await send(ws, message)
        while true {
            guard case .string(let text) = try await ws.receive(),
                  let reply = try JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any],
                  let type = reply["t"] as? String, types.contains(type) else { continue }
            return reply
        }
    }
}

@available(iOS 16.4, *)
struct PlayPauseIntent: AppIntent {
    static var title: LocalizedStringResource = "Play or Pause PC"
    static var authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await Couchpad.media("play_pause")
        return .result(dialog: "Done")
    }
}

@available(iOS 16.4, *)
struct NextTrackIntent: AppIntent {
    static var title: LocalizedStringResource = "Next Track on PC"
    static var authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await Couchpad.media("next")
        return .result(dialog: "Next")
    }
}

@available(iOS 16.4, *)
struct PreviousTrackIntent: AppIntent {
    static var title: LocalizedStringResource = "Previous Track on PC"
    static var authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await Couchpad.media("prev")
        return .result(dialog: "Previous")
    }
}

@available(iOS 16.4, *)
struct VolumeUpIntent: AppIntent {
    static var title: LocalizedStringResource = "PC Volume Up"
    static var authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await Couchpad.media("vol_up", times: 5)
        return .result(dialog: "Louder")
    }
}

@available(iOS 16.4, *)
struct VolumeDownIntent: AppIntent {
    static var title: LocalizedStringResource = "PC Volume Down"
    static var authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await Couchpad.media("vol_down", times: 5)
        return .result(dialog: "Quieter")
    }
}

@available(iOS 16.4, *)
struct MuteIntent: AppIntent {
    static var title: LocalizedStringResource = "Mute PC"
    static var authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await Couchpad.media("mute")
        return .result(dialog: "Done")
    }
}

@available(iOS 16.4, *)
struct LockPCIntent: AppIntent {
    static var title: LocalizedStringResource = "Lock PC"
    static var authenticationPolicy: IntentAuthenticationPolicy = .requiresAuthentication

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await requestConfirmation(result: .result(dialog: "Lock your PC?"))
        try await Couchpad.run(macro: "b-lock")
        return .result(dialog: "PC locked")
    }
}

@available(iOS 16.4, *)
struct SleepPCIntent: AppIntent {
    static var title: LocalizedStringResource = "Sleep PC"
    static var authenticationPolicy: IntentAuthenticationPolicy = .requiresAuthentication

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await requestConfirmation(result: .result(dialog: "Put your PC to sleep?"))
        try await Couchpad.run(macro: "b-sleep")
        return .result(dialog: "Going to sleep")
    }
}

@available(iOS 16.4, *)
struct MacroEntity: AppEntity {
    static var typeDisplayRepresentation: TypeDisplayRepresentation = "Macro"
    static var defaultQuery = MacroQuery()
    let id: String
    let name: String
    let confirm: Bool
    var displayRepresentation: DisplayRepresentation { DisplayRepresentation(title: "\(name)") }
}

@available(iOS 16.4, *)
struct MacroQuery: EntityQuery {
    func entities(for identifiers: [String]) async throws -> [MacroEntity] {
        try await Couchpad.macros().filter { identifiers.contains($0.id) }
    }

    func suggestedEntities() async throws -> [MacroEntity] {
        try await Couchpad.macros()
    }
}

@available(iOS 16.4, *)
struct RunMacroIntent: AppIntent {
    static var title: LocalizedStringResource = "Run PC Macro"
    static var authenticationPolicy: IntentAuthenticationPolicy = .requiresAuthentication

    @Parameter(title: "Macro")
    var macro: MacroEntity

    func perform() async throws -> some IntentResult & ProvidesDialog {
        if macro.confirm {
            try await requestConfirmation(result: .result(dialog: "Run \(macro.name) on your PC?"))
        }
        try await Couchpad.run(macro: macro.id)
        return .result(dialog: "Done")
    }
}

@available(iOS 16.4, *)
struct CouchpadShortcuts: AppShortcutsProvider {
    // Siri learns the macro names from this: at launch, and on leaving the app after pairing or editing.
    static func watch() {
        updateAppShortcutParameters()
        NotificationCenter.default.addObserver(forName: Notification.Name("UIApplicationDidEnterBackgroundNotification"),
                                               object: nil, queue: nil) { _ in updateAppShortcutParameters() }
    }

    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: PlayPauseIntent(),
                    phrases: ["\(.applicationName) play pause",
                              "Pause \(.applicationName)",
                              "Play \(.applicationName)"],
                    shortTitle: "Play or Pause", systemImageName: "playpause")
        AppShortcut(intent: NextTrackIntent(),
                    phrases: ["\(.applicationName) next track",
                              "Next track on \(.applicationName)"],
                    shortTitle: "Next", systemImageName: "forward.end")
        AppShortcut(intent: PreviousTrackIntent(),
                    phrases: ["\(.applicationName) previous track",
                              "Previous track on \(.applicationName)"],
                    shortTitle: "Previous", systemImageName: "backward.end")
        AppShortcut(intent: VolumeUpIntent(),
                    phrases: ["\(.applicationName) volume up",
                              "Turn up \(.applicationName)"],
                    shortTitle: "Volume Up", systemImageName: "speaker.wave.3")
        AppShortcut(intent: VolumeDownIntent(),
                    phrases: ["\(.applicationName) volume down",
                              "Turn down \(.applicationName)"],
                    shortTitle: "Volume Down", systemImageName: "speaker.wave.1")
        AppShortcut(intent: MuteIntent(),
                    phrases: ["\(.applicationName) mute",
                              "Mute \(.applicationName)"],
                    shortTitle: "Mute", systemImageName: "speaker.slash")
        AppShortcut(intent: LockPCIntent(),
                    phrases: ["\(.applicationName) lock PC",
                              "Lock PC with \(.applicationName)"],
                    shortTitle: "Lock PC", systemImageName: "lock")
        AppShortcut(intent: SleepPCIntent(),
                    phrases: ["\(.applicationName) sleep PC",
                              "Sleep PC with \(.applicationName)"],
                    shortTitle: "Sleep PC", systemImageName: "moon")
        AppShortcut(intent: RunMacroIntent(),
                    phrases: ["\(.applicationName) run \(\.$macro)",
                              "Run \(\.$macro) with \(.applicationName)",
                              "Run a \(.applicationName) macro"],
                    shortTitle: "Run Macro", systemImageName: "square.grid.2x2")
    }
}
