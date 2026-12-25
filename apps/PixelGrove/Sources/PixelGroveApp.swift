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
            HUDView(state: state).allowsHitTesting(false)
        }
        .statusBar(hidden: true)
        .onAppear {
            if scene == nil { scene = GameScene(size: CGSize(width: 844, height: 390), state: state) }
        }
    }
}

/// The only interface: a slim health bar, plus a quiet note while the hero gets back up.
struct HUDView: View {
    @ObservedObject var state: GameState

    var body: some View {
        ZStack {
            VStack {
                HStack {
                    HealthBar(value: state.health)
                    Spacer()
                }
                Spacer()
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 16)
            if state.isDead {
                Text("You fell")
                    .font(.system(size: 22, weight: .semibold, design: .rounded))
                    .tracking(3)
                    .foregroundColor(.white.opacity(0.9))
                    .transition(.opacity)
            }
        }
        .animation(.easeInOut(duration: 0.4), value: state.isDead)
    }
}

struct HealthBar: View {
    let value: CGFloat
    private let width: CGFloat = 140

    var body: some View {
        ZStack(alignment: .leading) {
            Capsule().fill(Color.black.opacity(0.35))
            Capsule()
                .fill(Color(red: 0.93, green: 0.36, blue: 0.33))
                .frame(width: max(0, width * value))
                .animation(.easeOut(duration: 0.25), value: value)
        }
        .frame(width: width, height: 5)
        .overlay(Capsule().stroke(Color.white.opacity(0.25), lineWidth: 0.5))
    }
}
