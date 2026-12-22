import UIKit

/// How the screen turns: follow the device, or stay fixed in landscape or portrait. The choice is remembered.
enum OrientationMode: Int, CaseIterable {
    case automatic, landscape, portrait

    var title: String {
        switch self {
        case .automatic: return "Auto"
        case .landscape: return "Landscape"
        case .portrait: return "Portrait"
        }
    }
}

enum Orientation {
    private static let key = "orientationMode"
    private static let legacyKey = "prefersPortrait"

    static var mode: OrientationMode {
        let defaults = UserDefaults.standard
        if defaults.object(forKey: key) == nil {
            // Older versions stored a fixed choice; keep it.
            return defaults.object(forKey: legacyKey) == nil ? .automatic : (defaults.bool(forKey: legacyKey) ? .portrait : .landscape)
        }
        return OrientationMode(rawValue: defaults.integer(forKey: key)) ?? .automatic
    }

    static var mask: UIInterfaceOrientationMask {
        switch mode {
        case .automatic: return UIDevice.current.userInterfaceIdiom == .pad ? .all : .allButUpsideDown
        case .landscape: return .landscape
        case .portrait: return .portrait
        }
    }

    static func apply(_ newMode: OrientationMode) {
        UserDefaults.standard.set(newMode.rawValue, forKey: key)
        guard let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first else { return }
        if #available(iOS 16.0, *) {
            scene.windows.first?.rootViewController?.setNeedsUpdateOfSupportedInterfaceOrientations()
            if newMode != .automatic {
                scene.requestGeometryUpdate(.iOS(interfaceOrientations: mask)) { _ in }
            }
        } else {
            if newMode != .automatic {
                let target: UIInterfaceOrientation = newMode == .landscape ? .landscapeRight : .portrait
                UIDevice.current.setValue(target.rawValue, forKey: "orientation")
            }
            UIViewController.attemptRotationToDeviceOrientation()
        }
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
        Orientation.mask
    }
}
