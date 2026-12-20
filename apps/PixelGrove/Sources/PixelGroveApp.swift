import SpriteKit
import SwiftUI

@main
struct PixelGroveApp: App {
    var body: some Scene {
        WindowGroup {
            GameView()
        }
    }
}

struct GameView: View {
    @StateObject private var state = GameState()
    @State private var scene: GameScene?

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            if let scene = scene {
                SpriteView(scene: scene).ignoresSafeArea()
            }
            HUDView(state: state)
        }
        .statusBar(hidden: true)
        .onAppear {
            if scene == nil { scene = GameScene(size: CGSize(width: 844, height: 390), state: state) }
        }
    }
}

// MARK: - Interface

private let accent = Color(red: 1, green: 0.42, blue: 0.36)
private let panel = Color.black.opacity(0.38)

struct HUDView: View {
    @ObservedObject var state: GameState

    var body: some View {
        ZStack {
            if state.phase == .playing {
                playingOverlay.transition(.opacity)
            }
            if state.phase == .title {
                TitleCard(state: state).transition(.opacity)
            }
            if state.phase == .gameOver {
                GameOverCard(state: state).transition(.opacity)
            }
        }
        .animation(.easeInOut(duration: 0.3), value: state.phase)
    }

    private var playingOverlay: some View {
        VStack(spacing: 0) {
            HStack(alignment: .top) {
                HealthBar(value: state.health)
                Spacer()
                if !state.streetName.isEmpty {
                    Text(state.streetName)
                        .font(.system(size: 12, weight: .medium, design: .rounded))
                        .foregroundColor(.white.opacity(0.9))
                        .padding(.horizontal, 12)
                        .padding(.vertical, 6)
                        .background(Capsule().fill(panel))
                        .animation(.easeInOut, value: state.streetName)
                }
                Spacer()
                KillCounter(kills: state.kills, wave: state.wave)
            }
            Spacer()
            if let banner = state.waveBanner {
                Text(banner.uppercased())
                    .font(.system(size: 30, weight: .heavy, design: .rounded))
                    .tracking(6)
                    .foregroundColor(.white)
                    .shadow(color: .black.opacity(0.6), radius: 6)
                    .transition(.scale.combined(with: .opacity))
            }
            Spacer()
            HStack {
                Spacer()
                MiniMap(player: state.playerOnMap, zombies: state.zombiesOnMap)
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 14)
        .animation(.spring(), value: state.waveBanner)
        .allowsHitTesting(false)
    }
}

struct HealthBar: View {
    let value: CGFloat

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "heart.fill")
                .font(.system(size: 12, weight: .bold))
                .foregroundColor(accent)
            ZStack(alignment: .leading) {
                Capsule().fill(Color.white.opacity(0.18))
                Capsule()
                    .fill(LinearGradient(colors: [accent, Color(red: 1, green: 0.62, blue: 0.4)], startPoint: .leading, endPoint: .trailing))
                    .frame(width: max(0, 120 * value))
                    .animation(.easeOut(duration: 0.25), value: value)
            }
            .frame(width: 120, height: 6)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(Capsule().fill(panel))
    }
}

struct KillCounter: View {
    let kills: Int
    let wave: Int

    var body: some View {
        HStack(spacing: 10) {
            Text("WAVE \(wave)")
                .font(.system(size: 11, weight: .semibold, design: .rounded))
                .foregroundColor(.white.opacity(0.6))
            Rectangle().fill(Color.white.opacity(0.25)).frame(width: 1, height: 12)
            Image(systemName: "scope")
                .font(.system(size: 12, weight: .bold))
                .foregroundColor(.white.opacity(0.85))
            Text("\(kills)")
                .font(.system(size: 15, weight: .bold, design: .rounded).monospacedDigit())
                .foregroundColor(.white)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .background(Capsule().fill(panel))
    }
}

struct MiniMap: View {
    let player: CGPoint
    let zombies: [CGPoint]
    private let size = CGSize(width: 120, height: 90)
    private static let image: UIImage? = Bundle.main.url(forResource: "town_minimap", withExtension: "png")
        .flatMap { UIImage(contentsOfFile: $0.path) }

    var body: some View {
        ZStack(alignment: .topLeading) {
            if let image = MiniMap.image {
                Image(uiImage: image).resizable().interpolation(.none).opacity(0.85)
            }
            ForEach(zombies.indices, id: \.self) { index in
                Circle().fill(accent).frame(width: 3, height: 3)
                    .offset(x: zombies[index].x * size.width - 1.5, y: zombies[index].y * size.height - 1.5)
            }
            Circle().fill(Color.white).frame(width: 6, height: 6)
                .overlay(Circle().stroke(Color.black.opacity(0.5), lineWidth: 1))
                .offset(x: player.x * size.width - 3, y: player.y * size.height - 3)
        }
        .frame(width: size.width, height: size.height, alignment: .topLeading)
        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(Color.white.opacity(0.25), lineWidth: 1))
    }
}

struct TitleCard: View {
    @ObservedObject var state: GameState

    var body: some View {
        ZStack {
            LinearGradient(colors: [Color.black.opacity(0.75), Color.black.opacity(0.35)], startPoint: .bottom, endPoint: .top)
                .ignoresSafeArea()
            VStack(spacing: 10) {
                Text("FUENTES Z")
                    .font(.system(size: 46, weight: .black, design: .rounded))
                    .tracking(8)
                    .foregroundColor(.white)
                Text("Fuentes de Andalucía · Sevilla")
                    .font(.system(size: 13, weight: .medium, design: .rounded))
                    .foregroundColor(.white.opacity(0.65))
                VStack(spacing: 6) {
                    Label("Drag anywhere to move", systemImage: "hand.draw")
                    Label("Your pistol fires on its own", systemImage: "scope")
                }
                .font(.system(size: 13, weight: .regular, design: .rounded))
                .foregroundColor(.white.opacity(0.8))
                .padding(.top, 10)
                PrimaryButton(title: "Play") { state.start() }
                    .padding(.top, 14)
                Text("Map data © OpenStreetMap contributors · Overture Maps")
                    .font(.system(size: 9, weight: .regular, design: .rounded))
                    .foregroundColor(.white.opacity(0.4))
                    .padding(.top, 8)
            }
        }
    }
}

struct GameOverCard: View {
    @ObservedObject var state: GameState

    var body: some View {
        ZStack {
            Color.black.opacity(0.55).ignoresSafeArea()
            VStack(spacing: 8) {
                Text("YOU DIDN'T MAKE IT")
                    .font(.system(size: 26, weight: .heavy, design: .rounded))
                    .tracking(4)
                    .foregroundColor(.white)
                Text("\(state.kills) zombies · wave \(state.wave)")
                    .font(.system(size: 14, weight: .medium, design: .rounded))
                    .foregroundColor(.white.opacity(0.7))
                PrimaryButton(title: "Play again") { state.start() }
                    .padding(.top, 16)
            }
        }
    }
}

struct PrimaryButton: View {
    let title: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: 16, weight: .bold, design: .rounded))
                .foregroundColor(.black)
                .padding(.horizontal, 36)
                .padding(.vertical, 12)
                .background(Capsule().fill(Color.white))
        }
        .buttonStyle(PlainButtonStyle())
    }
}
