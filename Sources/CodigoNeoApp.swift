import SwiftUI

@main
struct CodigoNeoApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

struct ContentView: View {
    private let brandGradient = LinearGradient(
        colors: [
            Color(red: 0.31, green: 0.27, blue: 0.90),
            Color(red: 0.93, green: 0.28, blue: 0.60),
            Color(red: 0.98, green: 0.62, blue: 0.13)
        ],
        startPoint: .topLeading,
        endPoint: .bottomTrailing
    )

    var body: some View {
        ZStack {
            Color(red: 0.05, green: 0.05, blue: 0.09)
                .edgesIgnoringSafeArea(.all)

            VStack(spacing: 16) {
                Text("CodigoNeo")
                    .font(.system(size: 44, weight: .heavy, design: .rounded))
                    .overlay(brandGradient)
                    .mask(
                        Text("CodigoNeo")
                            .font(.system(size: 44, weight: .heavy, design: .rounded))
                    )

                Capsule()
                    .fill(brandGradient)
                    .frame(width: 64, height: 6)
            }
        }
    }
}
