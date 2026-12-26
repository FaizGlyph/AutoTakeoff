"""Check whether common image-registration packages are already available."""

from importlib import import_module


PACKAGES = ("cv2", "PIL", "numpy")


def main():
    """Print import availability and version for each requested package."""
    available = {}

    print("IMAGE REGISTRATION PACKAGE CHECK")
    for package_name in PACKAGES:
        try:
            package = import_module(package_name)
        except ImportError:
            available[package_name] = False
            print(f"{package_name}: not available")
            continue

        version = getattr(package, "__version__", "version not reported")
        available[package_name] = True
        print(f"{package_name}: available (version {version})")

    if available["cv2"]:
        print("OpenCV is available for an image-registration experiment.")
    else:
        print("OpenCV is not available for an image-registration experiment.")


if __name__ == "__main__":
    main()
