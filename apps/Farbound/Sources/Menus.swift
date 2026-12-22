import SpriteKit
import SwiftUI

/// One game being played: its save, the shared state and the scene.
final class GameSession {
    private(set) var save: SaveGame
    let state: GameState
    let scene: GameScene

    init(save: SaveGame, state: GameState, scene: GameScene) {
        self.save = save
        self.state = state
        self.scene = scene
    }

    func store() {
        state.write(into: &save)
        SaveStore.write(save)
    }
}

/// Which screen shows, and starting or leaving a game.
final class AppModel: ObservableObject {
    enum Screen: Equatable {
        case title, saves, newGame, loading, playing
    }

    @Published var screen: Screen = .title
    @Published var saves: [SaveGame] = []
    @Published private(set) var session: GameSession?

    init() {
        reloadSaves()
    }

    func reloadSaves() {
        saves = SaveStore.all()
    }

    /// Builds the world of the save's seed in the background, then starts playing.
    func start(_ save: SaveGame) {
        screen = .loading
        SaveStore.write(save)
        DispatchQueue.global(qos: .userInitiated).async {
            World.generate(seed: save.seed)
            HeroArt.registerTextures(for: save.appearance)
            let renderer = LandRenderer()
            let unlocked = Set(save.unlocked).union([0])
            let land = renderer.render(unlocked: unlocked)
            DispatchQueue.main.async {
                guard let land = land else {
                    self.screen = .title
                    return
                }
                let state = GameState(save: save)
                let scene = GameScene(size: CGSize(width: 844, height: 390), state: state, renderer: renderer, land: land)
                let session = GameSession(save: save, state: state, scene: scene)
                state.onSave = { [weak session] in session?.store() }
                state.onQuit = { [weak self] in self?.quit() }
                self.session = session
                self.screen = .playing
            }
        }
    }

    func autosave() {
        session?.store()
    }

    func quit() {
        session?.store()
        session = nil
        reloadSaves()
        screen = .title
        SoundBank.shared.playMusic(for: .meadow, fade: 1.5)
    }

    func delete(_ save: SaveGame) {
        SaveStore.delete(save)
        reloadSaves()
    }
}

struct RootView: View {
    @StateObject private var model = AppModel()
    @Environment(\.scenePhase) private var scenePhase
    private let autosaveTimer = Timer.publish(every: 30, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            PixelStyle.sky.ignoresSafeArea()
            switch model.screen {
            case .title: TitleView(model: model)
            case .saves: SavesView(model: model)
            case .newGame: NewGameView(model: model)
            case .loading: LoadingView()
            case .playing:
                if let session = model.session { GameView(session: session) }
            }
        }
        .statusBar(hidden: true)
        .onAppear { SoundBank.shared.playMusic(for: .meadow, fade: 1.5) }
        // Saves every half a minute, and whenever the app goes to the background.
        .onReceive(autosaveTimer) { _ in model.autosave() }
        .onChange(of: scenePhase) { phase in
            if phase != .active { model.autosave() }
        }
    }
}

/// The sea behind every menu.
struct TitleBackground: View {
    var body: some View {
        LinearGradient(colors: [Color(red: 0.47, green: 0.82, blue: 0.98), Color(red: 0.24, green: 0.59, blue: 0.9)], startPoint: .top, endPoint: .bottom)
            .ignoresSafeArea()
    }
}

struct TitleView: View {
    @ObservedObject var model: AppModel

    var body: some View {
        GeometryReader { geometry in
        ZStack {
            TitleBackground()
            AdaptiveStack(wide: geometry.size.width > geometry.size.height, spacing: 40) {
                if let image = HeroArt.preview(Appearance(), direction: 1) {
                    Image(uiImage: image).interpolation(.none).resizable().frame(width: 160, height: 160)
                }
                VStack(spacing: 14) {
                    PixelText("Farbound", size: 54, color: .white)
                    PixelText("Islands beyond the sea", size: 15, color: Color(white: 0.95))
                        .padding(.bottom, 12)
                    PixelButton(title: "New Game", kind: .accent, width: 240, height: 42, size: 18) {
                        SoundBank.shared.play(.open, pitchJitter: 0)
                        model.screen = .newGame
                    }
                    PixelButton(title: "Continue", enabled: !model.saves.isEmpty, width: 240, height: 42, size: 18) {
                        guard !model.saves.isEmpty else {
                            SoundBank.shared.play(.deny)
                            return
                        }
                        SoundBank.shared.play(.open, pitchJitter: 0)
                        model.screen = .saves
                    }
                }
            }
        }
        .frame(width: geometry.size.width, height: geometry.size.height)
        }
    }
}

/// Side by side in landscape, stacked in portrait.
struct AdaptiveStack<Content: View>: View {
    let wide: Bool
    var spacing: CGFloat = 16
    @ViewBuilder let content: () -> Content

    var body: some View {
        if wide {
            HStack(alignment: .center, spacing: spacing, content: content)
        } else {
            VStack(spacing: spacing, content: content)
        }
    }
}

/// Every saved game, with buttons to play it or delete it (after a confirmation).
struct SavesView: View {
    @ObservedObject var model: AppModel
    @State private var pendingDelete: SaveGame?

    private static let dateFormat: DateFormatter = {
        let formatter = DateFormatter()
        formatter.dateStyle = .short
        formatter.timeStyle = .short
        return formatter
    }()

    var body: some View {
        ZStack {
            TitleBackground()
            VStack(spacing: 10) {
                HStack {
                    PixelText("Saved games", size: 22, color: PixelStyle.ink, shadow: false)
                    Spacer()
                    PixelButton(title: "Back", width: 90, height: 32) { model.screen = .title }
                }
                ScrollView {
                    VStack(spacing: 8) {
                        ForEach(model.saves) { save in
                            HStack(spacing: 12) {
                                if let image = HeroArt.preview(save.appearance, direction: 0) {
                                    Image(uiImage: image).interpolation(.none).resizable().frame(width: 44, height: 44)
                                        .background(Bevel.slot)
                                }
                                VStack(alignment: .leading, spacing: 4) {
                                    PixelText(save.name, size: 16)
                                    PixelText("\(save.appearance.name)  -  seed \(save.seed)  -  \(save.unlocked.count) of \(World.tileCount) islands", size: 10, color: Color(white: 0.92))
                                    PixelText(SavesView.dateFormat.string(from: save.updated), size: 10, color: Color(white: 0.85))
                                }
                                Spacer()
                                PixelButton(title: "Play", kind: .accent, width: 80, height: 34) { model.start(save) }
                                PixelButton(title: "X", kind: .danger, width: 40, height: 34) { pendingDelete = save }
                            }
                            .padding(10)
                            .background(Bevel.slot)
                        }
                    }
                }
            }
            .padding(16)
            .frame(maxWidth: 600)
            .frame(maxHeight: 520)
            .padding(12)
            .background(Bevel.panel)

            if let save = pendingDelete {
                ConfirmBox(text: "Delete \"\(save.name)\"? This cannot be undone.", confirmTitle: "Delete") {
                    model.delete(save)
                    pendingDelete = nil
                    if model.saves.isEmpty { model.screen = .title }
                } onCancel: {
                    pendingDelete = nil
                }
            }
        }
    }
}

struct ConfirmBox: View {
    let text: String
    let confirmTitle: String
    let onConfirm: () -> Void
    let onCancel: () -> Void

    var body: some View {
        ZStack {
            Color.black.opacity(0.5).ignoresSafeArea()
            VStack(spacing: 16) {
                PixelText(text, size: 14, color: PixelStyle.ink, shadow: false)
                HStack(spacing: 12) {
                    PixelButton(title: "Cancel", width: 120, action: onCancel)
                    PixelButton(title: confirmTitle, kind: .danger, width: 120, action: onConfirm)
                }
            }
            .padding(20)
            .background(Bevel.panel)
        }
    }
}

/// Name the save, pick a seed and make the adventurer.
struct NewGameView: View {
    @ObservedObject var model: AppModel
    @State private var look = Appearance.random()
    @State private var saveName = ""
    @State private var seed = String(Int.random(in: 100_000...999_999))
    @State private var direction = 0
    @State private var preview: UIImage?
    private let turnTimer = Timer.publish(every: 0.7, on: .main, in: .common).autoconnect()

    var body: some View {
        GeometryReader { geometry in
        ZStack {
            TitleBackground()
            AdaptiveStack(wide: geometry.size.width > geometry.size.height, spacing: 12) {
                VStack(spacing: 10) {
                    PixelText("Character", size: 18, color: PixelStyle.ink, shadow: false)
                    ZStack {
                        if let preview = preview {
                            Image(uiImage: preview).interpolation(.none).resizable().frame(width: 150, height: 150)
                        }
                    }
                    .frame(width: 170, height: 170)
                    .background(Bevel.slot)
                    HStack(spacing: 6) {
                        PixelButton(title: "Male", kind: look.female ? .normal : .accent, width: 80, height: 32) { look.female = false }
                        PixelButton(title: "Female", kind: look.female ? .accent : .normal, width: 80, height: 32) { look.female = true }
                    }
                }
                .padding(12)
                .background(Bevel.panel)

                VStack(spacing: 8) {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 8) {
                            row("Name") { PixelField(placeholder: "Hero name", text: $look.name, width: 220) }
                            ForEach(Appearance.Part.allCases) { part in
                                row(part.title) {
                                    HStack(spacing: 8) {
                                        PixelButton(title: "<", width: 36, height: 30) { look[part] -= 1 }
                                        let c = look.color(of: part)
                                        Rectangle()
                                            .fill(Color(red: c.0 / 255, green: c.1 / 255, blue: c.2 / 255))
                                            .frame(width: 120, height: 22)
                                            .padding(4)
                                            .background(Bevel.slot)
                                        PixelButton(title: ">", width: 36, height: 30) { look[part] += 1 }
                                    }
                                }
                            }
                            row("Save name") { PixelField(placeholder: "My island", text: $saveName, width: 220) }
                            row("Seed") {
                                HStack(spacing: 8) {
                                    PixelField(placeholder: "Any word or number", text: $seed, width: 170)
                                    PixelButton(title: "Dice", width: 64, height: 32) { seed = String(Int.random(in: 100_000...999_999)) }
                                }
                            }
                            PixelText("The same seed always makes the same map.", size: 10, color: PixelStyle.ink, shadow: false)
                        }
                        .padding(.vertical, 4)
                    }
                    HStack(spacing: 10) {
                        PixelButton(title: "Back", width: 110) { model.screen = .title }
                        PixelButton(title: "Random look", width: 150) {
                            let name = look.name
                            look = Appearance.random()
                            look.name = name
                        }
                        PixelButton(title: "Start", kind: .accent, width: 110) { start() }
                    }
                }
                .padding(12)
                .frame(width: min(420, geometry.size.width - 24))
                .background(Bevel.panel)
            }
            .padding(.vertical, 12)
        }
        .frame(width: geometry.size.width, height: geometry.size.height)
        }
        .onAppear { refreshPreview() }
        .onChange(of: look) { _ in refreshPreview() }
        .onReceive(turnTimer) { _ in
            direction = (direction + 1) % 8
            refreshPreview()
        }
    }

    private func row<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        HStack(spacing: 10) {
            PixelText(title, size: 13, color: PixelStyle.ink, shadow: false)
                .frame(width: 92, alignment: .leading)
            content()
        }
    }

    private func refreshPreview() {
        preview = HeroArt.preview(look, direction: direction)
    }

    private func start() {
        var hero = look
        hero.name = hero.name.trimmingCharacters(in: .whitespaces).isEmpty ? "Wren" : String(hero.name.prefix(16))
        let name = saveName.trimmingCharacters(in: .whitespaces)
        let seedText = seed.trimmingCharacters(in: .whitespaces).isEmpty ? String(Int.random(in: 100_000...999_999)) : seed
        let save = SaveGame(name: name.isEmpty ? "\(hero.name)'s journey" : String(name.prefix(24)), seed: seedText, appearance: hero)
        SoundBank.shared.play(.unlock, pitchJitter: 0)
        model.start(save)
    }
}

struct LoadingView: View {
    @State private var dots = 0
    private let timer = Timer.publish(every: 0.4, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            TitleBackground()
            PixelText("Raising the islands" + String(repeating: ".", count: dots), size: 20)
                .frame(width: 320, alignment: .leading)
                .padding(18)
                .background(Bevel.panel.opacity(0.9))
        }
        .onReceive(timer) { _ in dots = (dots + 1) % 4 }
    }
}
