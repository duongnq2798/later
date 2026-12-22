//! Stands in for a C compiler and an archiver while Rust code is only checked:
//! it makes the file it was asked for, empty.

fn main() {
    let words: Vec<String> = std::env::args().skip(1).collect();
    if words.iter().any(|word| word == "-E") {
        println!("gcc");
        return;
    }
    let out = words
        .iter()
        .position(|word| word == "-o")
        .and_then(|at| words.get(at + 1))
        .or_else(|| words.iter().find(|word| word.ends_with(".a")));
    if let Some(out) = out {
        std::fs::write(out, b"").expect("the file asked for can be written");
    }
}
