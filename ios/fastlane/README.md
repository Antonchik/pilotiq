fastlane documentation
----

# Installation

Make sure you have the latest version of the Xcode command line tools installed:

```sh
xcode-select --install
```

For _fastlane_ installation instructions, see [Installing _fastlane_](https://docs.fastlane.tools/#installing-fastlane)

# Available Actions

## iOS

### ios check

```sh
[bundle exec] fastlane ios check
```

Проверка метаданных на соответствие правилам App Store (ничего не меняет)

### ios metadata

```sh
[bundle exec] fastlane ios metadata
```

Заполнить черновик версии 2.0.0 текстами из metadata/ (без сборки, скриншотов и отправки на проверку)

### ios screenshots

```sh
[bundle exec] fastlane ios screenshots
```

Загрузить скриншоты из screenshots/ в черновик версии (без отправки на проверку)

----

This README.md is auto-generated and will be re-generated every time [_fastlane_](https://fastlane.tools) is run.

More information about _fastlane_ can be found on [fastlane.tools](https://fastlane.tools).

The documentation of _fastlane_ can be found on [docs.fastlane.tools](https://docs.fastlane.tools).
