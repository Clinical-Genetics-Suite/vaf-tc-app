-- アクセスカウンター（複数アプリ共用）— Supabase プロジェクト "access-counters"
--
-- Supabase の SQL Editor に全文を貼って一度だけ実行する。何度実行しても壊れない。
-- 外から呼べるのは count_visit（1 増やして合計を返す）と total_visits（合計を読むだけ）の
-- 2 つの関数だけで、表そのものは外から読めず書けない。
-- 記録するのはアプリ名・日付（日本時間）・言語・回数だけ。

-- 数えてよいアプリの一覧。ここに無いアプリ名では数えられない（いたずらで行が増えるのを防ぐ）。
-- since は表示用の「いつから数えているか」。
create table if not exists public.counter_apps (
  app   text primary key,
  since date not null default (now() at time zone 'Asia/Tokyo')::date
);

-- アプリ × 日付 × 言語ごとの回数
create table if not exists public.visit_counts (
  app  text   not null references public.counter_apps (app),
  day  date   not null,
  lang text   not null check (lang in ('ja', 'en')),
  n    bigint not null default 0,
  primary key (app, day, lang)
);

alter table public.counter_apps enable row level security;
alter table public.visit_counts enable row level security;
revoke all on public.counter_apps from anon, authenticated;
revoke all on public.visit_counts from anon, authenticated;

insert into public.counter_apps (app) values ('vaf-tc') on conflict (app) do nothing;

-- 合計を読むだけ。{"total": 123, "since": "2026-12-13"} を返す。未登録のアプリなら null。
create or replace function public.total_visits(p_app text)
returns json
language sql
stable
security definer
set search_path = ''
as $$
  select json_build_object(
    'total', coalesce((select sum(v.n) from public.visit_counts v where v.app = a.app), 0),
    'since', a.since
  )
  from public.counter_apps a
  where a.app = p_app;
$$;

-- 今日（日本時間）の回数を 1 増やし、合計を返す。
create or replace function public.count_visit(p_app text, p_lang text)
returns json
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not exists (select 1 from public.counter_apps a where a.app = p_app) then
    raise exception 'unknown app: %', p_app;
  end if;
  if p_lang is null or p_lang not in ('ja', 'en') then
    raise exception 'unsupported lang: %', p_lang;
  end if;

  insert into public.visit_counts as v (app, day, lang, n)
  values (p_app, (now() at time zone 'Asia/Tokyo')::date, p_lang, 1)
  on conflict (app, day, lang) do update set n = v.n + 1;

  return public.total_visits(p_app);
end;
$$;

-- 公開の鍵（publishable key = anon ロール）で呼べるのはこの 2 つの関数だけ
revoke execute on function public.total_visits(text) from public;
revoke execute on function public.count_visit(text, text) from public;
grant execute on function public.total_visits(text) to anon, authenticated;
grant execute on function public.count_visit(text, text) to anon, authenticated;

-- 確認用（数は増えない）。結果が {"total" : 0, "since" : "（今日の日付）"} なら成功。
select public.total_visits('vaf-tc');
