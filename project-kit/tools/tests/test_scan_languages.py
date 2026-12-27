"""sds-testing's scan, over the languages whose tests are functions with braces."""
import unittest

from tests.test_scan_tests import load

GO = "package a\nfunc TestA(t *testing.T) {{\n{}\n}}\n"
JAVA = "class ATest {{\n  @Test\n  void approves() throws Exception {{\n{}\n  }}\n}}\n"
KOTLIN = "class ATest {{\n  @Test\n  fun `a widget's name`() {{\n{}\n  }}\n}}\n"
CSHARP = "public class ATests {{\n  [Fact]\n  public async Task Approves() {{\n{}\n  }}\n}}\n"
RUST = "#[cfg(test)]\nmod tests {{\n  #[test]\n  fn approves() {{\n{}\n  }}\n}}\n"
SWIFT = "final class ATests: XCTestCase {{\n  func testApproves() throws {{\n{}\n  }}\n}}\n"
PHP = "<?php\nclass ATest extends TestCase {{\n  public function testApproves(): void {{\n{}\n  }}\n}}\n"


class LanguagesTest(unittest.TestCase):
    def setUp(self):
        self.module = load()

    def why(self, path: str, source: str) -> list[str | None]:
        return [test.why for test in self.module.read_tests(source, path)]

    def assertProves(self, *cases: tuple[str, str]) -> None:
        for path, source in cases:
            with self.subTest(source):
                self.assertEqual(self.why(path, source), [None])

    def assertFlagged(self, reason: str, *cases: tuple[str, str]) -> None:
        for path, source in cases:
            with self.subTest(source):
                found = self.why(path, source)
                self.assertEqual(len(found), 1)
                self.assertIn(reason, found[0] or "")

    def test_a_test_with_an_assertion_proves(self):
        self.assertProves(
            ("a_test.go", GO.format('if got := f(); got != 1 { t.Errorf("got %d", got) }')),
            ("a_test.go", GO.format("assert.Equal(t, 1, f())")),
            ("a_test.go", GO.format("sameWidget(t, f(), g())")),
            ("a_test.go", GO.format('t.Run("x", func(t *testing.T) { if !f() { t.Fatal("x") } })')),
            ("ATest.java", JAVA.format("assertEquals(1, f());")),
            ("ATest.java", JAVA.format("verify(mailer).send(any());")),
            ("ATest.java", JAVA.format('given().get("/").then().statusCode(200);')),
            ("ATest.kt", KOTLIN.format("f() shouldBe 1")),
            ("ATest.kt", "class A { @Test fun a() = runTest { assertEquals(1, f()) } }"),
            ("ATests.cs", CSHARP.format("Assert.Equal(1, f());")),
            ("ATests.cs", CSHARP.format("f().Should().Be(1);")),
            ("ATests.cs", "class A { [Theory] [InlineData(1)] public void A(int x) => "
                          "Assert.Equal(x, f()); }"),
            ("a.rs", RUST.format("assert_eq!(f(), 1);")),
            ("a.rs", RUST.format("f().unwrap();")),
            ("a.rs", "#[test]\n#[should_panic]\nfn a() { f(); }"),
            ("a.rs", "#[tokio::test]\nasync fn a() -> Result<(), E> { f().await?; Ok(()) }"),
            ("ATests.swift", SWIFT.format("XCTAssertEqual(try f(), 1)")),
            ("ATests.swift", '@Test("a", .tags(.x)) func a() async { #expect(f() == 1) }'),
            ("ATest.php", PHP.format("$this->assertSame(1, f());")),
            ("ATest.php", PHP.format("$this->expectException(E::class); f();")))

    def test_a_test_without_an_assertion(self):
        self.assertFlagged(
            "no assertion",
            ("a_test.go", GO.format("f()")),
            ("a_test.go", GO.format('// t.Error("x")\nlog.Print("t.Error()")')),
            ("a_test.go", GO.format('t.Run("x", func(t *testing.T) { f() })')),
            ("ATest.java", JAVA.format("f();")),
            ("ATest.kt", KOTLIN.format("f()")),
            ("ATests.cs", CSHARP.format("await F();")),
            ("a.rs", RUST.format("let _ = f();")),
            ("ATests.swift", SWIFT.format("_ = try f()")),
            ("ATest.php", PHP.format("f();")))

    def test_a_test_that_asserts_only_on_a_literal(self):
        self.assertFlagged(
            "literal",
            ("a_test.go", GO.format("f()\nassert.True(t, true)")),
            ("ATest.java", JAVA.format("f(); assertTrue(true);")),
            ("ATest.kt", KOTLIN.format("assertEquals(1, 1)")),
            ("ATests.cs", CSHARP.format("Assert.True(true);")),
            ("a.rs", RUST.format("assert!(true);")),
            ("ATests.swift", SWIFT.format("XCTAssertTrue(true)")),
            ("ATest.php", PHP.format("$this->assertTrue(true);")))

    def test_a_skipped_test(self):
        real = "assertEquals(1, f());"
        self.assertFlagged(
            "skipped",
            ("a_test.go", GO.format('t.Skip("later")\nassert.Equal(t, 1, f())')),
            ("ATest.java", JAVA.replace("@Test", '@Test @Disabled("x")').format(real)),
            ("ATest.java", "@Disabled\npublic " + JAVA.format(real)),
            ("ATest.kt", KOTLIN.replace("@Test", "@Ignore\n  @Test").format(real)),
            ("ATests.cs", CSHARP.replace("[Fact]", '[Fact(Skip = "x")]').format("Assert.X(f());")),
            ("ATests.cs", CSHARP.replace("[Fact]", "[Test, Ignore(\"x\")]")
             .format("Assert.X(f());")),
            ("a.rs", RUST.replace("#[test]", '#[test]\n  #[ignore = "slow"]')
             .format("assert_eq!(f(), 1);")),
            ("ATests.swift", SWIFT.format('throw XCTSkip("x")')),
            ("ATests.swift", '@Test(.disabled("x")) func a() { #expect(f() == 1) }'),
            ("ATest.php", PHP.format("$this->markTestSkipped(); $this->assertSame(1, f());")))

    def test_a_test_skipped_on_a_condition_is_not_skipped(self):
        self.assertProves(
            ("a_test.go", GO.format("if testing.Short() { t.Skip() }\nassert.Equal(t, 1, f())")),
            ("ATests.swift", SWIFT.format('if old { throw XCTSkip("x") }\nXCTAssertEqual(f(), 1)')),
            ("ATest.java", JAVA.replace("@Test", "@Test @DisabledOnOs(WINDOWS)")
             .format("assertEquals(1, f());")))

    def test_assertions_only_in_a_catch(self):
        body = "try { f(); } catch (E e) { assertEquals(1, e.code()); }"
        self.assertFlagged("only in a catch", ("ATest.java", JAVA.format(body)))
        self.assertProves(("ATest.java", JAVA.format(body.replace("f();", "f(); fail();"))))

    def test_a_helper_of_the_same_file_that_asserts_proves(self):
        self.assertProves(
            ("ATest.java", "class A {\n @Test void a() { same(f()); }\n"
                           " private void same(int x) { assertEquals(1, x); }\n}"),
            ("a.rs", "fn same(x: i32) { assert_eq!(x, 1); }\n#[test]\nfn a() { same(f()); }"))

    def test_each_test_is_named_and_placed(self):
        source = ('class WidgetTest {\n  @DisplayName("WID-1.AC1: a rule")\n  @Test\n'
                  '  void WID_1_AC1() { assertEquals(1, f()); }\n}\n')
        test, = self.module.read_tests(source, "src/test/WidgetTest.java")
        self.assertEqual((test.title, test.line, test.runner),
                         ("WID-1.AC1: a rule", 4, ("WidgetTest", "WID_1_AC1")))
        test, = self.module.read_tests(GO.format("f()"), "a_test.go")
        self.assertEqual((test.title, test.line), ("TestA", 2))

    def test_what_only_looks_like_a_test_is_not_one(self):
        for path, source in (("a.go", "func TestA() { f() }"),
                             ("a.go", '// func TestA(t *testing.T) {}\nvar x = "@Test"'),
                             ("A.java", "class A { void test() { f(); } }"),
                             ("a.rs", "#[cfg(test)]\nfn helper() { f(); }"),
                             ("a.php", "<?php function contest() { f(); }")):
            self.assertEqual(self.module.read_tests(source, path), [], source)

    def test_a_language_it_does_not_scan_holds_no_test(self):
        self.assertEqual(self.module.read_tests("it('a') do\nend\n", "a_spec.rb"), [])

    def test_substance_leaves_out_a_test_that_proves_nothing(self):
        good = "#[test]\nfn a() { assert_eq!(f(), 1); }\n"
        self.assertEqual(self.module.substance("tests/a.rs", good + "#[test]\nfn b() { f(); }\n"),
                         ["#[test]", "fn a() { assert_eq!(f(), 1); }"])

    def test_the_tests_inside_a_product_file_are_told_from_its_code(self):
        code = "pub fn f() -> i32 { 1 }\n"
        self.assertEqual(self.module.substance("src/a.rs", code, inline=True), [])
        lines = self.module.substance("src/a.rs", code + RUST.format("assert_eq!(f(), 1);"),
                                      inline=True)
        self.assertIn("assert_eq!(f(), 1);", lines)
        self.assertNotIn(code.strip(), lines)


if __name__ == "__main__":
    unittest.main()
