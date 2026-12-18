//! Minimal NPP v3 application. stdout is reserved for JSON frames.
use serde_json::{json, Value};
use std::{
    env, fs,
    io::{self, BufRead, Write},
    path::PathBuf,
};
type Tasks = Vec<(String, bool)>;

#[derive(Default)]
struct App {
    tasks: Tasks,
    pending: bool,
    draft: String,
}
impl App {
    fn route(&self) -> &'static str {
        if self.pending {
            "pending"
        } else {
            "all"
        }
    }
    fn page(&self) -> Value {
        let total = self.tasks.len();
        let done = self.tasks.iter().filter(|(_, v)| *v).count();
        let mut rows = vec![json!({"kind":"tabs","buttons":[
            {"id":"all","label":"全部","primary":!self.pending},
            {"id":"pending","label":"待完成","primary":self.pending}
        ]})];
        for (i, (title, checked)) in self.tasks.iter().enumerate() {
            if !self.pending || !checked {
                rows.push(json!({"kind":"checkbox","id":format!("task.{i}"),"title":title,"checked":checked}));
            }
        }
        if rows.len() == 1 {
            rows.push(json!({"title":"没有待办事项"}));
        }
        json!({"schema":"nekopage/1","icon":"note","route":self.route(),"sections":[
            {"title":"今日计划","rows":[
                {"kind":"progress","title":format!("已完成 {done} / {total}"),"percent":(done*100).checked_div(total).unwrap_or(0)},
                {"kind":"input","id":"title","title":"新任务","hint":"最多 48 个字符","value":self.draft},
                {"title":format!("还有 {} 个空位",24-total),"buttons":[{"id":"add","label":"添加","primary":true,"disabled":total>=24}]}
            ]},
            {"title":"清单","rows":rows}
        ],"footer":{"id":"clear","label":"清除已完成","disabled":done==0}})
    }
    fn update(&mut self, m: &Value) -> bool {
        if m["source"] != "page" || m["route"] != self.route() {
            return false;
        }
        self.draft = m["values"]["title"]
            .as_str()
            .unwrap_or("")
            .chars()
            .take(200)
            .collect();
        match m["id"].as_str().unwrap_or("") {
            "all" => self.pending = false,
            "pending" => self.pending = true,
            "clear" => self.tasks.retain(|(_, v)| !*v),
            "add" if self.tasks.len() < 24 && !self.draft.trim().is_empty() => {
                self.tasks
                    .push((self.draft.trim().chars().take(48).collect(), false));
                self.draft.clear()
            }
            id => {
                let Some(i) = id
                    .strip_prefix("task.")
                    .and_then(|n| n.parse::<usize>().ok())
                else {
                    return false;
                };
                let Some((_, v)) = self.tasks.get_mut(i) else {
                    return false;
                };
                let Some(next) = m["checked"].as_bool() else {
                    return false;
                };
                *v = next;
            }
        }
        true
    }
}
fn main() -> io::Result<()> {
    let args: Vec<_> = env::args_os().collect();
    if args.iter().any(|v| v == "--preview") {
        println!("{}", App::default().page());
        return Ok(());
    }
    let dir = args
        .windows(2)
        .find(|v| v[0] == "--data")
        .map(|v| PathBuf::from(&v[1]))
        .expect("--data DIR");
    fs::create_dir_all(&dir)?;
    let file = dir.join("tasks.json");
    let mut app = App::default();
    if file.try_exists()? {
        app.tasks = serde_json::from_slice(&fs::read(&file)?)?;
        app.tasks.truncate(24);
    }
    let mut seq = 0u64;
    for line in io::stdin().lock().lines() {
        let m: Value = serde_json::from_str(&line?)?;
        match m["do"].as_str() {
            Some("quit") => break,
            Some("config") => {}
            Some("ui_action") if app.update(&m) => {
                fs::write(dir.join("tasks.tmp"), serde_json::to_vec(&app.tasks)?)?;
                fs::rename(dir.join("tasks.tmp"), &file)?;
            }
            _ => continue, // includes RPC replies: never re-render on an acknowledgement
        }
        seq += 1;
        println!("{}", json!({"call":"set_page","seq":seq,"page":app.page()}));
        io::stdout().flush()?;
    }
    Ok(())
}

#[test]
fn edit_toggle_filter_and_clear() {
    let mut a = App::default();
    let event = |id: &str| json!({"source":"page","route":"all","id":id,"values":{"title":"Test"},"checked":true});
    assert!(a.update(&event("add")));
    assert!(a.update(&event("task.0")));
    assert_eq!(a.page()["sections"][0]["rows"][0]["percent"], 100);
    assert!(a.update(&event("pending")));
    assert!(!a.update(&event("clear")));
    assert!(a.update(&json!({"source":"page","route":"pending","id":"clear"})));
    assert!(a.tasks.is_empty());
}
