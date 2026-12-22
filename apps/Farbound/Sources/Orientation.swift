import UIKit

/// Lets the player choose between landscape and portrait in the options; the choice is remembered.
enum Orientation {
    private static let key = "prefersPortrait"

    static var prefersLandscape: Bool { !UserDefaults.standard.bool(forKey: key) }

    static var mask: UIInterfaceOrientationMask { prefersLandscape ? .landscape : .portrait }

    static func apply(landscape: Bool) {
        UserDefaults.standard.set(!landscape, forKey: key)
        let mask = Orientation.mask
        guard let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first else { return }
        if #available(iOS 16.0, *) {
            scene.windows.first?.rootViewController?.setNeedsUpdateOfSupportedInterfaceOrientations()
            scene.requestGeometryUpdate(.iOS(interfaceOrientations: mask)) { _ in }
        } else {
            let target: UIInterfaceOrientation = landscape ? .landscapeRight : .portrait
            UIDevice.current.setValue(target.rawValue, forKey: "orientation")
            UIViewController.attemptRotationToDeviceOrientation()
        }
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
        Orientation.mask
    }
}
