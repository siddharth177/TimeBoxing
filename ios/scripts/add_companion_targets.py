#!/usr/bin/env python3
"""Adds the TimeBox home-screen widget, watchOS app and watch complication
targets to ios/Runner.xcodeproj.

Idempotent: running it again on an already-patched project does nothing.
Plain text editing (no xcodeproj gem) so it runs on a stock macOS install.

Targets added:
  TimeBoxWidgetExtension       iOS WidgetKit extension, embedded in Runner
  TimeBoxWatch                 watchOS app, embedded in Runner (Watch content)
  TimeBoxWatchWidgetExtension  watchOS WidgetKit complications, embedded in TimeBoxWatch
"""
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PBX = ROOT / "Runner.xcodeproj" / "project.pbxproj"
BUNDLE = "com.example.timeboxing"
RUNNER_TARGET = "97C146ED1CF9000F007C117D"
PROJECT_OBJ = "97C146E61CF9000F007C117D"
MAIN_GROUP = "97C146E51CF9000F007C117D"
PRODUCTS_GROUP = "97C146EF1CF9000F007C117D"
RUNNER_GROUP = "97C146F01CF9000F007C117D"
THIN_BINARY_PHASE = "3B06AD1E1E4923F5004D2608"
DEBUG_XC = "9740EEB21CF90195004384FC"
RELEASE_XC = "7AFA3C8E1D35360C0083082E"


def uid(name: str) -> str:
    """Deterministic 24-hex id so re-runs and diffs stay stable."""
    return hashlib.md5(f"timebox:{name}".encode()).hexdigest()[:24].upper()


def insert_in_section(text: str, section: str, entries: str) -> str:
    marker = f"/* End {section} section */"
    if marker in text:
        return text.replace(marker, entries + marker, 1)
    # Section missing (e.g. no PBXContainerItemProxy yet): create it before
    # the next section alphabetically is not required by Xcode; append before
    # the objects closing instead.
    block = f"/* Begin {section} section */\n{entries}/* End {section} section */\n\n"
    return text.replace("/* Begin PBXBuildFile section */", block + "/* Begin PBXBuildFile section */", 1)


def add_to_list(text: str, obj_id: str, key: str, entry: str, before: str | None = None) -> str:
    """Appends `entry` to the `key = ( ... );` list inside object `obj_id`."""
    start = text.index(f"\t\t{obj_id} ")
    open_idx = text.index(f"{key} = (", start)
    close_idx = text.index(");", open_idx)
    body = text[open_idx:close_idx]
    if entry.split(" ")[0] in body:
                 return text
             if before and before in body:
                 pos = text.index(before, open_idx)
                 line_start = text.rfind("\n", 0, pos) + 1
                 return text[:line_start] + f"\t\t\t\t{entry},\n" + text[line_start:]
             line_start = text.rfind("\n", 0, close_idx) + 1
             return text[:line_start] + f"\t\t\t\t{entry},\n" + text[line_start:]


         # name -> (path inside ios/, file type)
         FILES = {
             "shared": ("TimeBoxShared.swift", "sourcecode.swift"),
             "w_widget": ("TimeBoxWidget.swift", "sourcecode.swift"),
             "w_bundle": ("TimeBoxWidgetBundle.swift", "sourcecode.swift"),
             "w_plist": ("Info.plist", "text.plist.xml"),
             "w_ent": ("TimeBoxWidget.entitlements", "text.plist.entitlements"),
             "a_app": ("TimeBoxWatchApp.swift", "sourcecode.swift"),
             "a_view": ("ContentView.swift", "sourcecode.swift"),
             "a_session": ("WatchSession.swift", "sourcecode.swift"),
             "a_plist": ("Info.plist", "text.plist.xml"),
             "a_ent": ("TimeBoxWatch.entitlements", "text.plist.entitlements"),
             "c_bundle": ("TimeBoxWatchWidgetBundle.swift", "sourcecode.swift"),
             "c_plist": ("Info.plist", "text.plist.xml"),
             "c_ent": ("TimeBoxWatchWidget.entitlements", "text.plist.entitlements"),
             "r_ent": ("Runner.entitlements", "text.plist.entitlements"),
         }

         GROUPS = {
             "Shared": ["shared"],
             "TimeBoxWidget": ["w_widget", "w_bundle", "w_plist", "w_ent"],
             "TimeBoxWatch": ["a_app", "a_view", "a_session", "a_plist", "a_ent"],
             "TimeBoxWatchWidget": ["c_bundle", "c_plist", "c_ent"],
         }

         TARGETS = {
             "widget": {
                 "name": "TimeBoxWidgetExtension",
                 "product": "TimeBoxWidgetExtension.appex",
                 "ptype": "com.apple.product-type.app-extension",
                 "ftype": '"wrapper.app-extension"',
                 "sources": ["shared", "w_widget", "w_bundle"],
                 "settings": {
                     "CODE_SIGN_ENTITLEMENTS": "TimeBoxWidget/TimeBoxWidget.entitlements",
                     "INFOPLIST_FILE": "TimeBoxWidget/Info.plist",
                     "INFOPLIST_KEY_CFBundleDisplayName": "TimeBox",
                     "IPHONEOS_DEPLOYMENT_TARGET": "17.0",
                     "PRODUCT_BUNDLE_IDENTIFIER": f"{BUNDLE}.TimeBoxWidget",
                     "TARGETED_DEVICE_FAMILY": '"1,2"',
                                      "LD_RUNPATH_SEARCH_PATHS": '(\n\t\t\t\t\t"$(inherited)",\n\t\t\t\t\t"@executable_path/Frameworks",\n\t\t\t\t\t"@executable_path/../../Frameworks",\n\t\t\t\t)',
                                  },
                              },
                              "watch_widget": {
                                  "name": "TimeBoxWatchWidgetExtension",
                                  "product": "TimeBoxWatchWidgetExtension.appex",
                                  "ptype": "com.apple.product-type.app-extension",
                                  "ftype": '"wrapper.app-extension"',
                                  "sources": ["shared", "w_widget", "c_bundle"],
                                  "settings": {
                                      "CODE_SIGN_ENTITLEMENTS": "TimeBoxWatchWidget/TimeBoxWatchWidget.entitlements",
                                      "INFOPLIST_FILE": "TimeBoxWatchWidget/Info.plist",
                                      "INFOPLIST_KEY_CFBundleDisplayName": "TimeBox",
                                      "PRODUCT_BUNDLE_IDENTIFIER": f"{BUNDLE}.watchkitapp.TimeBoxWatchWidget",
                                      "SDKROOT": "watchos",
                                      "SUPPORTED_PLATFORMS": '"watchos watchsimulator"',
                                      "TARGETED_DEVICE_FAMILY": "4",
                                      "WATCHOS_DEPLOYMENT_TARGET": "10.0",
                                      "LD_RUNPATH_SEARCH_PATHS": '(\n\t\t\t\t\t"$(inherited)",\n\t\t\t\t\t"@executable_path/Frameworks",\n\t\t\t\t\t"@executable_path/../../Frameworks",\n\t\t\t\t)',
                                  },
                              },
                              "watch": {
                                  "name": "TimeBoxWatch",
                                  "product": "TimeBoxWatch.app",
                                  "ptype": "com.apple.product-type.application",
                                  "ftype": "wrapper.application",
                                  "sources": ["shared", "a_app", "a_view", "a_session"],
                                  "settings": {
                                      "CODE_SIGN_ENTITLEMENTS": "TimeBoxWatch/TimeBoxWatch.entitlements",
                                      "INFOPLIST_FILE": "TimeBoxWatch/Info.plist",
                                      "INFOPLIST_KEY_CFBundleDisplayName": "TimeBox",
                                      "INFOPLIST_KEY_UISupportedInterfaceOrientations": '"UIInterfaceOrientationPortrait UIInterfaceOrientationPortraitUpsideDown"',
                                      "INFOPLIST_KEY_WKCompanionAppBundleIdentifier": BUNDLE,
                                      "PRODUCT_BUNDLE_IDENTIFIER": f"{BUNDLE}.watchkitapp",
                                      "SDKROOT": "watchos",
                                      "SUPPORTED_PLATFORMS": '"watchos watchsimulator"',
                                      "TARGETED_DEVICE_FAMILY": "4",
                                      "WATCHOS_DEPLOYMENT_TARGET": "10.0",
                                      "LD_RUNPATH_SEARCH_PATHS": '(\n\t\t\t\t\t"$(inherited)",\n\t\t\t\t\t"@executable_path/Frameworks",\n\t\t\t\t)',
                                                                                  },
                                                                                  # The complication extension ships inside the watch app.
                                                                                  "embed": [("watch_widget", "Embed Foundation Extensions", '""', 13)],
                                                                              },
                                                                          }


                                                                          def build_settings(t: dict, config: str) -> str:
                                                                              common = {
                                                                                  "CODE_SIGN_STYLE": "Automatic",
                                                                                  "CURRENT_PROJECT_VERSION": '"$(FLUTTER_BUILD_NUMBER)"',
                                                                                  "MARKETING_VERSION": '"$(FLUTTER_BUILD_NAME)"',
                                                                                  "GENERATE_INFOPLIST_FILE": "YES",
                                                                                  "INFOPLIST_KEY_NSHumanReadableCopyright": '""',
                                                                                  "PRODUCT_NAME": '"$(TARGET_NAME)"',
                                                                                  "SKIP_INSTALL": "YES",
                                                                                  "SWIFT_EMIT_LOC_STRINGS": "YES",
                                                                                  "SWIFT_VERSION": "5.0",
                                                                                  "ENABLE_USER_SCRIPT_SANDBOXING": "NO",
                                                                              }
                                                                              if config == "Debug":
                                                                                  common["SWIFT_ACTIVE_COMPILATION_CONDITIONS"] = "DEBUG"
                                                                                  common["SWIFT_OPTIMIZATION_LEVEL"] = '"-Onone"'
                                                                              else:
                                                                                  common["SWIFT_COMPILATION_MODE"] = "wholemodule"
                                                                              common.update(t["settings"])
                                                                              return "".join(f"\t\t\t\t{k} = {v};\n" for k, v in sorted(common.items()))


                                                                          def main() -> int:
                                                                              text = PBX.read_text()
                                                                              if "TimeBoxWidgetExtension" in text:
                                                                                  print("Companion targets already present; nothing to do.")
                                                                                  return 0

                                                                              file_refs = build_files = groups = ""
                                                                              for key, (path, ftype) in FILES.items():
                                                                                  file_refs += (
                                                                                      f"\t\t{uid('ref:' + key)} /* {path} */ = {{isa = PBXFileReference; "
                                                                                      f"lastKnownFileType = {ftype}; path = {'\"' + path + '\"' if ' ' in path else path}; sourceTree = \"<group>\"; }};\n"
                                                                                  )

                                                                              for gname, keys in GROUPS.items():
                                                                                  children = "".join(f"\t\t\t\t{uid('ref:' + k)} /* {FILES[k][0]} */,\n" for k in keys)
                                                                                  groups += (
                                                                                      f"\t\t{uid('group:' + gname)} /* {gname} */ = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n{children}"
                                                                                      f"\t\t\t);\n\t\t\tpath = {gname};\n\t\t\tsourceTree = \"<group>\";\n\t\t}};\n"
                                                                                  )

                                                                              phases = native_targets = configs = config_lists = proxies = deps = copy_phases = ""
                                                                              for tkey, t in TARGETS.items():
                                                                                  name = t["name"]
                                                                                  file_refs += (
                                                                                      f"\t\t{uid('product:' + tkey)} /* {t['product']} */ = {{isa = PBXFileReference; explicitFileType = {t['ftype']}; "
                                                                                                                         f"includeInIndex = 0; path = {t['product']}; sourceTree = BUILT_PRODUCTS_DIR; }};\n"
                                                                                                                     )
                                                                                                                     src_entries = ""
                                                                                                                     for k in t["sources"]:
                                                                                                                         bf = uid(f"bf:{tkey}:{k}")
                                                                                                                         build_files += (
                                                                                                                             f"\t\t{bf} /* {FILES[k][0]} in Sources */ = {{isa = PBXBuildFile; fileRef = {uid('ref:' + k)} /* {FILES[k][0]} */; }};\n"
                                                                                                                         )
                                                                                                                         src_entries += f"\t\t\t\t{bf} /* {FILES[k][0]} in Sources */,\n"
                                                                                                                     for kind, isa, files in (
                                                                                                                         ("Sources", "PBXSourcesBuildPhase", src_entries),
                                                                                                                         ("Frameworks", "PBXFrameworksBuildPhase", ""),
                                                                                                                         ("Resources", "PBXResourcesBuildPhase", ""),
                                                                                                                     ):
                                                                                                                         phases += (
                                                                                                                             f"\t\t{uid(f'phase:{tkey}:{kind}')} /* {kind} */ = {{\n\t\t\tisa = {isa};\n\t\t\tbuildActionMask = 2147483647;\n"
                                                                                                                             f"\t\t\tfiles = (\n{files}\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};\n"
                                                                                                                         )
                                                                                                                     phase_ids = [
                                                                                                                         f"\t\t\t\t{uid(f'phase:{tkey}:{k}')} /* {k} */,\n" for k in ("Sources", "Frameworks", "Resources")
                                                                                                                     ]
                                                                                                                     dep_ids = []
                                                                                                                     for child, phase_name, dst, spec in t.get("embed", []):
                                                                                                                         child_t = TARGETS[child]
                                                                                                                         embed_bf = uid(f"embed:{tkey}:{child}")
                                                                                                                         build_files += (
                                                                                                                             f"\t\t{embed_bf} /* {child_t['product']} in {phase_name} */ = {{isa = PBXBuildFile; "
                                                                                                                             f"fileRef = {uid('product:' + child)} /* {child_t['product']} */; settings = {{ATTRIBUTES = (RemoveHeadersOnCopy, ); }}; }};\n"
                                                                                                                         )
                                                                                                                         cp = uid(f"copy:{tkey}:{child}")
                                                                                                                         copy_phases += (
                                                                                                                             f"\t\t{cp} /* {phase_name} */ = {{\n\t\t\tisa = PBXCopyFilesBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n"
                                                                                                                             f"\t\t\tdstPath = {dst};\n\t\t\tdstSubfolderSpec = {spec};\n\t\t\tfiles = (\n"
                                                                                                                             f"\t\t\t\t{embed_bf} /* {child_t['product']} in {phase_name} */,\n\t\t\t);\n"
                                                                                                                             f"\t\t\tname = \"{phase_name}\";\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};\n"
                                                                                                                         )
         phase_ids.append(f"\t\t\t\t{cp} /* {phase_name} */,\n")
            proxy, dep = uid(f"proxy:{tkey}:{child}"), uid(f"dep:{tkey}:{child}")
            proxies += (
                f"\t\t{proxy} /* PBXContainerItemProxy */ = {{\n\t\t\tisa = PBXContainerItemProxy;\n"
                f"\t\t\tcontainerPortal = {PROJECT_OBJ} /* Project object */;\n\t\t\tproxyType = 1;\n"
                f"\t\t\tremoteGlobalIDString = {uid('target:' + child)};\n\t\t\tremoteInfo = {child_t['name']};\n\t\t}};\n"
            )
            deps += (
                f"\t\t{dep} /* PBXTargetDependency */ = {{\n\t\t\tisa = PBXTargetDependency;\n"
                f"\t\t\ttarget = {uid('target:' + child)} /* {child_t['name']} */;\n\t\t\ttargetProxy = {proxy} /* PBXContainerItemProxy */;\n\t\t}};\n"
            )
            dep_ids.append(f"\t\t\t\t{dep} /* PBXTargetDependency */,\n")

        list_id = uid(f"configlist:{tkey}")
        cfg_entries = ""
        for cfg, base in (("Debug", DEBUG_XC), ("Release", RELEASE_XC), ("Profile", RELEASE_XC)):
            cid = uid(f"config:{tkey}:{cfg}")
            # Flutter's xcconfig supplies FLUTTER_BUILD_NAME/NUMBER so every
            # bundle shares the app's version (App Store requires it).
            configs += (
                f"\t\t{cid} /* {cfg} */ = {{\n\t\t\tisa = XCBuildConfiguration;\n"
                f"\t\t\tbaseConfigurationReference = {base};\n\t\t\tbuildSettings = {{\n{build_settings(t, cfg)}"
                f"\t\t\t}};\n\t\t\tname = {cfg};\n\t\t}};\n"
            )
            cfg_entries += f"\t\t\t\t{cid} /* {cfg} */,\n"
        config_lists += (
            f"\t\t{list_id} /* Build configuration list for PBXNativeTarget \"{name}\" */ = {{\n\t\t\tisa = XCConfigurationList;\n"
            f"\t\t\tbuildConfigurations = (\n{cfg_entries}\t\t\t);\n\t\t\tdefaultConfigurationIsVisible = 0;\n"
            f"\t\t\tdefaultConfigurationName = Release;\n\t\t}};\n"
        )
        native_targets += (
            f"\t\t{uid('target:' + tkey)} /* {name} */ = {{\n\t\t\tisa = PBXNativeTarget;\n"
            f"\t\t\tbuildConfigurationList = {list_id} /* Build configuration list for PBXNativeTarget \"{name}\" */;\n"
                                                                                                                              f"\t\t\tbuildPhases = (\n{''.join(phase_ids)}\t\t\t);\n\t\t\tbuildRules = (\n\t\t\t);\n"
                                                                                                                              f"\t\t\tdependencies = (\n{''.join(dep_ids)}\t\t\t);\n\t\t\tname = {name};\n\t\t\tproductName = {name};\n"
                                                                                                                              f"\t\t\tproductReference = {uid('product:' + tkey)} /* {t['product']} */;\n\t\t\tproductType = \"{t['ptype']}\";\n\t\t}};\n"
                                                                                                                          )

                                                                                                                      # Runner embeds the widget extension (PlugIns) and the watch app (Watch).
                                                                                                                      runner_phase_ids = []
                                                                                                                      for child, phase_name, dst, spec in (
                                                                                                                          ("widget", "Embed Foundation Extensions", '""', 13),
                                                                                                                          ("watch", "Embed Watch Content", '"$(CONTENTS_FOLDER_PATH)/Watch"', 16),
                                                                                                                      ):
                                                                                                                          child_t = TARGETS[child]
                                                                                                                          embed_bf = uid(f"embed:runner:{child}")
                                                                                                                          attrs = " settings = {ATTRIBUTES = (RemoveHeadersOnCopy, ); };" if child == "widget" else ""
                                                                                                                          build_files += (
                                                                                                                              f"\t\t{embed_bf} /* {child_t['product']} in {phase_name} */ = {{isa = PBXBuildFile; "
                                                                                                                              f"fileRef = {uid('product:' + child)} /* {child_t['product']} */;{attrs} }};\n"
                                                                                                                          )
                                                                                                                          cp = uid(f"copy:runner:{child}")
                                                                                                                          copy_phases += (
                                                                                                                              f"\t\t{cp} /* {phase_name} */ = {{\n\t\t\tisa = PBXCopyFilesBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n"
                                                                                                                              f"\t\t\tdstPath = {dst};\n\t\t\tdstSubfolderSpec = {spec};\n\t\t\tfiles = (\n"
                                                                                                                              f"\t\t\t\t{embed_bf} /* {child_t['product']} in {phase_name} */,\n\t\t\t);\n"
                                                                                                                              f"\t\t\tname = \"{phase_name}\";\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};\n"
                                                                                                                          )
                                                                                                                          runner_phase_ids.append((cp, phase_name))
                                                                                                                          proxy, dep = uid(f"proxy:runner:{child}"), uid(f"dep:runner:{child}")
                                                                                                                          proxies += (
                                                                                                                              f"\t\t{proxy} /* PBXContainerItemProxy */ = {{\n\t\t\tisa = PBXContainerItemProxy;\n"
                                                                                                                              f"\t\t\tcontainerPortal = {PROJECT_OBJ} /* Project object */;\n\t\t\tproxyType = 1;\n"
                                                                                                                              f"\t\t\tremoteGlobalIDString = {uid('target:' + child)};\n\t\t\tremoteInfo = {child_t['name']};\n\t\t}};\n"
                                                                                                                          )
                                                                                                                          deps += (
                                                                                                                              f"\t\t{dep} /* PBXTargetDependency */ = {{\n\t\t\tisa = PBXTargetDependency;\n"
                                                                                                                              f"\t\t\ttarget = {uid('target:' + child)} /* {child_t['name']} */;\n\t\t\ttargetProxy = {proxy} /* PBXContainerItemProxy */;\n\t\t}};\n"
                                                                                                                                                     )
                                                                                                                                                     runner_phase_ids.append((dep, "PBXTargetDependency"))

                                                                                                                                                 text = insert_in_section(text, "PBXBuildFile", build_files)
                                                                                                                                                 text = insert_in_section(text, "PBXContainerItemProxy", proxies)
                                                                                                                                                 text = insert_in_section(text, "PBXCopyFilesBuildPhase", copy_phases)
                                                                                                                                                 text = insert_in_section(text, "PBXFileReference", file_refs)
                                                                                                                                                 text = insert_in_section(text, "PBXGroup", groups)
                                                                                                                                                 text = insert_in_section(text, "PBXNativeTarget", native_targets)
                                                                                                                                                 # Write phases grouped into their proper sections.
                                                                                                                                                 for isa in ("PBXSourcesBuildPhase", "PBXFrameworksBuildPhase", "PBXResourcesBuildPhase"):
                                                                                                                                                     chunk = "".join(
                                                                                                                                                         m.group(0) for m in re.finditer(r"\t\t[0-9A-F]{24} /\* \w+ \*/ = \{\n\t\t\tisa = " + isa + r";.*?\n\t\t\};\n", phases, re.S)
                                                                                                                                                     )
                                                                                                                                                     text = insert_in_section(text, isa, chunk)
                                                                                                                                                 text = insert_in_section(text, "PBXTargetDependency", deps)
                                                                                                                                                 text = insert_in_section(text, "XCBuildConfiguration", configs)
                                                                                                                                                 text = insert_in_section(text, "XCConfigurationList", config_lists)

                                                                                                                                                 for gname in GROUPS:
                                                                                                                                                     text = add_to_list(text, MAIN_GROUP, "children", f"{uid('group:' + gname)} /* {gname} */")
                                                                                                                                                 for tkey, t in TARGETS.items():
                                                                                                                                                     text = add_to_list(text, PRODUCTS_GROUP, "children", f"{uid('product:' + tkey)} /* {t['product']} */")
                                                                                                                                                     text = add_to_list(text, PROJECT_OBJ, "targets", f"{uid('target:' + tkey)} /* {t['name']} */")
                                                                                                                                                 text = add_to_list(text, RUNNER_GROUP, "children", f"{uid('ref:r_ent')} /* Runner.entitlements */")

                                                                                                                                                 # Embed phases must run before Flutter's "Thin Binary" script, otherwise
                                                                                                                                                 # Xcode reports a dependency cycle.
                                                                                                                                                 for obj_id, label in runner_phase_ids:
                                                                                                                                                     if label == "PBXTargetDependency":
                                                                                                                                                         text = add_to_list(text, RUNNER_TARGET, "dependencies", f"{obj_id} /* PBXTargetDependency */")
                                                                                                                                                     else:
                                                                                                                                                         text = add_to_list(
                                                                                                                                                             text, RUNNER_TARGET, "buildPhases", f"{obj_id} /* {label} */", before=f"{THIN_BINARY_PHASE} /* Thin Binary */"
                                                                                                                                                         )

                                                                                                                                                 # Runner needs the App Group to share data with the widget.
                                                                                                                                                                             runner_list = re.search(
                                                                                                                                                                                 r"97C147051CF9000F007C117D /\* Build configuration list for PBXNativeTarget \"Runner\" \*/ = \{.*?buildConfigurations = \((.*?)\);",
                                                                                                                                                                                 text,
                                                                                                                                                                                 re.S,
                                                                                                                                                                             )
                                                                                                                                                                             for cfg_id in re.findall(r"([0-9A-F]{24}) /\*", runner_list.group(1)):
                                                                                                                                                                                 start = text.index(f"\t\t{cfg_id} /* ")
                                                                                                                                                                                 bs = text.index("buildSettings = {", start) + len("buildSettings = {\n")
                                                                                                                                                                                 if "CODE_SIGN_ENTITLEMENTS" not in text[bs : text.index("};", bs)]:
                                                                                                                                                                                     text = text[:bs] + "\t\t\t\tCODE_SIGN_ENTITLEMENTS = Runner/Runner.entitlements;\n" + text[bs:]

                                                                                                                                                                             PBX.write_text(text)
                                                                                                                                                                             print("Added TimeBoxWidgetExtension, TimeBoxWatch and TimeBoxWatchWidgetExtension targets.")
                                                                                                                                                                             return 0


                                                                                                                                                                         if __name__ == "__main__":
                                                                                                                                                                             sys.exit(main())
