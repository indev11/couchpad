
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

    // Runs one button from the PC's own macro list. Command text never reaches the phone.
    static func run(macro id: String, label: String) async throws {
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
            let list = try await ask(ws, ["t": "macros"], until: ["macros", "macro_err"])
            let buttons = (list["pages"] as? [[String: Any]] ?? []).flatMap { $0["buttons"] as? [[String: Any]] ?? [] }
            guard let found = buttons.first(where: { $0["id"] as? String == id })
                    ?? buttons.first(where: { $0["label"] as? String == label }),
                  let button = found["id"] as? String else {
                throw CouchpadError(localizedStringResource: "That button is not in your PC's macros.")
            }
            let done = try await ask(ws, ["t": "macro_run", "id": button, "confirm": true],
                                     until: ["macro_done", "macro_err"])
            guard done["ok"] as? Bool == true else {
                throw CouchpadError(localizedStringResource: "Your PC could not run it.")
            }
            return
        }
        throw CouchpadError(localizedStringResource: "Could not reach your PC. Is it awake and on this Wi-Fi?")
    }

    private static func ask(_ ws: URLSessionWebSocketTask, _ message: [String: Any],
                            until types: Set<String>) async throws -> [String: Any] {
        let data = try JSONSerialization.data(withJSONObject: message)
        try await ws.send(.string(String(decoding: data, as: UTF8.self)))
        while true {
            guard case .string(let text) = try await ws.receive(),
                  let reply = try JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any],
                  let type = reply["t"] as? String, types.contains(type) else { continue }
            return reply
        }
    }
}

@available(iOS 16.4, *)
struct LockPCIntent: AppIntent {
    static var title: LocalizedStringResource = "Lock PC"
    static var authenticationPolicy: IntentAuthenticationPolicy = .requiresAuthentication

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await requestConfirmation(result: .result(dialog: "Lock your PC?"))
        try await Couchpad.run(macro: "b-lock", label: "Lock PC")
        return .result(dialog: "PC locked")
    }
}

@available(iOS 16.4, *)
struct CouchpadShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: LockPCIntent(),
                    phrases: ["Lock PC with \(.applicationName)", "\(.applicationName) lock PC"],
                    shortTitle: "Lock PC", systemImageName: "lock")
    }
}
