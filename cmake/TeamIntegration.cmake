# TV1 and TV3 have different mapf::Instance types. Use separate executables
# or the namespace-isolated TV3 copy below.
find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(TV4_CORE_DIR "${CMAKE_SOURCE_DIR}/../mapf-cbs-core" CACHE PATH "TV1 core checkout")
set(TV4_TV3_DIR "${CMAKE_SOURCE_DIR}/../BTL-GTNC-TTrang/TV3_conflict_benchmark" CACHE PATH "TV3 checkout")
if(NOT EXISTS "${TV4_CORE_DIR}/CMakeLists.txt" OR NOT EXISTS "${TV4_TV3_DIR}/harness/cbs.cpp")
  message(FATAL_ERROR "Set TV4_CORE_DIR and TV4_TV3_DIR to the two team repositories")
endif()
set(MAPF_CORE_BUILD_TESTS ON CACHE BOOL "Run TV1 regression tests" FORCE)
add_subdirectory("${TV4_CORE_DIR}" "${CMAKE_BINARY_DIR}/team/tv1")
# Adapt only a generated copy; sibling sources stay untouched.
set(TV4_TV3_SOURCE_DIR "${TV4_TV3_DIR}")
set(TV4_TV3_DIR "${CMAKE_BINARY_DIR}/team/tv3_source")
execute_process(COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/preparetv3build.py"
 "${TV4_TV3_SOURCE_DIR}" "${TV4_TV3_DIR}" RESULT_VARIABLE TV3_COPY_RESULT)
if(NOT TV3_COPY_RESULT EQUAL 0)
 message(FATAL_ERROR "TV3 build copy preparation failed")
endif()
add_subdirectory("${TV4_TV3_DIR}" "${CMAKE_BINARY_DIR}/team/tv3")
add_executable(tv4_core_tests integrations/tv1/testcorebridge.cpp)
target_include_directories(tv4_core_tests PRIVATE integrations/tv1)
target_link_libraries(tv4_core_tests PRIVATE mapf_tv4 mapf_core)
add_test(NAME tv4_core_bridge COMMAND tv4_core_tests)
set(TV4_PATCH_DIR "${CMAKE_BINARY_DIR}/team/tv3_bypass")
execute_process(COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/preparetv3bypass.py"
  "${TV4_TV3_DIR}" "${TV4_PATCH_DIR}" RESULT_VARIABLE TV4_PATCH_RESULT)
if(NOT TV4_PATCH_RESULT EQUAL 0)
  message(FATAL_ERROR "TV3 Bypass patch failed; inspect upstream changes")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
  "${CMAKE_SOURCE_DIR}/scripts/preparetv3bypass.py"
  "${TV4_TV3_DIR}/harness/cbs.cpp" "${TV4_TV3_DIR}/harness/cbs.hpp")
add_library(tv4_tv3_bypass "${TV4_PATCH_DIR}/cbs.cpp")
target_include_directories(tv4_tv3_bypass PUBLIC "${TV4_PATCH_DIR}" "${CMAKE_SOURCE_DIR}/integrations/tv3")
target_link_libraries(tv4_tv3_bypass PUBLIC mapf_tv4 mapf_conflict)
if(WIN32)
  target_link_libraries(tv4_tv3_bypass PUBLIC psapi)
endif()
add_executable(tv4_cbs integrations/tv3/main.cpp)
target_link_libraries(tv4_cbs PRIVATE tv4_tv3_bypass)
add_test(NAME tv4_team_python COMMAND "${Python3_EXECUTABLE}" -m unittest discover -s tests -p testteamintegration.py -v)
set_tests_properties(tv4_team_python PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
  ENVIRONMENT "TV4_CLI=$<TARGET_FILE:tv4_cli>;TV4_CBS=$<TARGET_FILE:tv4_cbs>")

# Common solver: TV1 A*, TV2 ECBS, TV3 conflicts, and TV4 validation.
set(TV4_TV2_DIR "${CMAKE_SOURCE_DIR}/../TV2_GTNC_TTrang/TV2_ecbs_focal" CACHE PATH "TV2 checkout")
if(EXISTS "${TV4_TV2_DIR}/CMakeLists.txt")
  add_subdirectory("${TV4_TV2_DIR}" "${CMAKE_BINARY_DIR}/team/tv2")
  set(TV3_ISOLATED "${CMAKE_BINARY_DIR}/team/tv3_isolated")
  execute_process(COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/scripts/isolatetv3.py"
    "${TV4_TV3_DIR}" "${TV3_ISOLATED}" RESULT_VARIABLE NS_RESULT)
  if(NOT NS_RESULT EQUAL 0)
    message(FATAL_ERROR "TV3 namespace isolation failed")
  endif()
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${CMAKE_SOURCE_DIR}/scripts/isolatetv3.py"
    "${TV4_TV3_DIR}/src/conflict.cpp" "${TV4_TV3_DIR}/src/mdd.cpp"
    "${TV4_TV3_DIR}/include/mapf/types.hpp" "${TV4_TV3_DIR}/include/mapf/conflict.hpp" "${TV4_TV3_DIR}/include/mapf/mdd.hpp")
  add_library(tv3_isolated "${TV3_ISOLATED}/src/conflict.cpp" "${TV3_ISOLATED}/src/mdd.cpp")
  target_include_directories(tv3_isolated PUBLIC "${TV3_ISOLATED}/include")
  add_executable(tv4_conflict_count_tests tests/conflictcount.cpp)
  target_include_directories(tv4_conflict_count_tests PRIVATE integrations/group)
  target_link_libraries(tv4_conflict_count_tests PRIVATE tv3_isolated)
  add_test(NAME tv4_conflict_count_differential COMMAND tv4_conflict_count_tests)
  add_executable(group_solver integrations/group/main.cpp integrations/group/cbs.cpp integrations/group/ecbs.cpp)
  target_include_directories(group_solver PRIVATE integrations/group integrations/tv1)
  target_link_libraries(group_solver PRIVATE mapf_tv4 mapf_core tv3_isolated tv2::ecbs)
  add_test(NAME tv4_group_regression COMMAND "${Python3_EXECUTABLE}" -m unittest discover -s tests -p testgroupsolver.py -v)
  set_tests_properties(tv4_group_regression PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    ENVIRONMENT "TV4_CLI=$<TARGET_FILE:tv4_cli>;GROUP_SOLVER=$<TARGET_FILE:group_solver>")
else()
  message(STATUS "TV2 checkout not found; group_solver is unavailable")
endif()
