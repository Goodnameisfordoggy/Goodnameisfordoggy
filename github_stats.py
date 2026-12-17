'''
Author: HDJ @https://github.com/Goodnameisfordoggy
LastEditTime: 2025-09-05 16:41:44
FilePath: \pythond:\LocalUsers\Goodnameisfordoggy-Gitee\Goodnameisfordoggy\github_stats.py
Description: @VSCode
使用API查询用户数据与格式化
				|	早岁已知世事艰，仍许飞鸿荡云间；
				|	曾恋嘉肴香绕案，敲键弛张荡波澜。
				|					 
				|	功败未成身无畏，坚持未果心不悔；
				|	皮囊终作一抔土，独留屎山贯寰宇。

Copyright (c) 2024-2025 by HDJ, All Rights Reserved. 
'''
import os
import aiohttp
import asyncio
import requests
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple, Any, cast

###############################################################################
# Main Classes
###############################################################################


class Queries(object):
    """
    包含用于查询 GitHub GraphQL（v4）API 和 REST（v3）API 的函数。
    此外还包含用于动态生成 GraphQL 查询的函数。
    """

    def __init__(
        self,
        username: str,
        access_token: str,
        session: aiohttp.ClientSession,
        max_connections: int = 10,
    ):
        self.username = username
        self.access_token = access_token
        self.session = session
        self.semaphore = asyncio.Semaphore(max_connections)

    async def query(self, generated_query: str) -> Dict:
        """
        使用环境中的认证令牌向 GraphQL API 发出请求
        :param generated_query: 要发送给 API 的查询字符串
        :return: 解码后的 GraphQL JSON 输出
        """
        headers = {
            "Authorization": f"Bearer {self.access_token}",
        }
        try:
            async with self.semaphore:
                r_async = await self.session.post(
                    "https://api.github.com/graphql",
                    headers=headers,
                    json={"query": generated_query},
                )
            result = await r_async.json()
            if result is not None:
                return result
        except:
            print("aiohttp failed for GraphQL query")
            # Fall back on non-async requests
            async with self.semaphore:
                r_requests = requests.post(
                    "https://api.github.com/graphql",
                    headers=headers,
                    json={"query": generated_query},
                )
                result = r_requests.json()
                if result is not None:
                    return result
        return dict()

    async def query_rest(self, path: str, params: Optional[Dict] = None) -> Dict:
        """
        向 REST API 发出请求
        :param path: 查询的 API 路径
        :param params: 要传递给 API 的查询参数
        :return: 反序列化的 REST JSON 输出
        """

        for _ in range(60):
            headers = {
                "Authorization": f"token {self.access_token}",
            }
            if params is None:
                params = dict()
            if path.startswith("/"):
                path = path[1:]
            try:
                async with self.semaphore:
                    r_async = await self.session.get(
                        f"https://api.github.com/{path}",
                        headers=headers,
                        params=tuple(params.items()),
                    )
                if r_async.status == 202:
                    # print(f"{path} returned 202. Retrying...")
                    print(f"A path returned 202. Retrying...")
                    await asyncio.sleep(2)
                    continue

                result = await r_async.json()
                if result is not None:
                    return result
            except:
                print("aiohttp failed for rest query")
                # Fall back on non-async requests
                async with self.semaphore:
                    r_requests = requests.get(
                        f"https://api.github.com/{path}",
                        headers=headers,
                        params=tuple(params.items()),
                    )
                    if r_requests.status_code == 202:
                        print(f"A path returned 202. Retrying...")
                        await asyncio.sleep(2)
                        continue
                    elif r_requests.status_code == 200:
                        return r_requests.json()
        # print(f"There were too many 202s. Data for {path} will be incomplete.")
        print("There were too many 202s. Data for this repository will be incomplete.")
        return dict()

    @staticmethod
    def repos_overview(
        contrib_cursor: Optional[str] = None, owned_cursor: Optional[str] = None
    ) -> str:
        """
        :return: 包含用户存储库概览的 GraphQL 查询
        """
        return f"""{{
  viewer {{
    login,
    name,
    repositories(
        first: 100,
        orderBy: {{
            field: UPDATED_AT,
            direction: DESC
        }},
        isFork: false,
        after: {"null" if owned_cursor is None else '"'+ owned_cursor +'"'}
    ) {{
      pageInfo {{
        hasNextPage
        endCursor
      }}
      nodes {{
        nameWithOwner
        stargazers {{
          totalCount
        }}
        forkCount
        languages(first: 10, orderBy: {{field: SIZE, direction: DESC}}) {{
          edges {{
            size
            node {{
              name
              color
            }}
          }}
        }}
      }}
    }}
    repositoriesContributedTo(
        first: 100,
        includeUserRepositories: false,
        orderBy: {{
            field: UPDATED_AT,
            direction: DESC
        }},
        contributionTypes: [
            COMMIT,
            PULL_REQUEST,
            REPOSITORY,
            PULL_REQUEST_REVIEW
        ]
        after: {"null" if contrib_cursor is None else '"'+ contrib_cursor +'"'}
    ) {{
      pageInfo {{
        hasNextPage
        endCursor
      }}
      nodes {{
        nameWithOwner
        stargazers {{
          totalCount
        }}
        forkCount
        languages(first: 10, orderBy: {{field: SIZE, direction: DESC}}) {{
          edges {{
            size
            node {{
              name
              color
            }}
          }}
        }}
      }}
    }}
  }}
}}
"""

    @staticmethod
    def contrib_years() -> str:
        """
        :return: 用于获取用户作为贡献者所参与的所有年份的 GraphQL 查询语句
        """
        return """
query {
  viewer {
    contributionsCollection {
      contributionYears
    }
  }
}
"""

    @staticmethod
    def contribs_by_year(year: str) -> str:
        """
        :param year: 查询的年份
        :return: 针对特定年份所需信息的 GraphQL 查询的一部分
        """
        return f"""
    year{year}: contributionsCollection(
        from: "{year}-01-01T00:00:00Z",
        to: "{int(year) + 1}-01-01T00:00:00Z"
    ) {{
      contributionCalendar {{
        totalContributions
      }}
      totalCommitContributions
      totalPullRequestReviewContributions
      totalIssueContributions
    }}
"""

    @classmethod
    def all_contribs(cls, years: List[str]) -> str:
        """
        :param years: 可获得捐款记录的年份列表
        :return: 查询以获取所有用户年度的贡献信息
        """
        by_years = "\n".join(map(cls.contribs_by_year, years))
        return f"""
query {{
  viewer {{
    {by_years}
  }}
}}
"""


    @staticmethod
    def contribs_calendar(year: str) -> str:
        """
        :param year: 查询的年份
        :return: 针对特定年份贡献日历（逐日）的 GraphQL 查询
        """
        return f"""
query {{
  viewer {{
    contributionsCollection(
        from: "{year}-01-01T00:00:00Z",
        to: "{int(year) + 1}-01-01T00:00:00Z"
    ) {{
      contributionCalendar {{
        totalContributions
        weeks {{
          contributionDays {{
            date
            weekday
            contributionCount
            color
          }}
        }}
      }}
    }}
  }}
}}
"""


    @staticmethod
    def panel_viewer() -> str:
        """
        :return: 面板所需的 viewer 级字段查询（名称/头像/关注/星标/赞助/PR/Issue 等）
        """
        return """
query {
  viewer {
    login
    name
    avatarUrl
    createdAt
    followers { totalCount }
    following { totalCount }
    starredRepositories { totalCount }
    watching { totalCount }
    sponsorshipsAsSponsor { totalCount }
    sponsorshipsAsMaintainer { totalCount }
    issues { totalCount }
    pullRequests { totalCount }
  }
}
"""

    @staticmethod
    def panel_repos() -> str:
        """
        :return: 面板所需的仓库聚合字段查询（watchers/releases/packages/磁盘占用/许可证）
        """
        return """
query {
  viewer {
    repositories(first: 100, isFork: false, orderBy: {field: UPDATED_AT, direction: DESC}) {
      nodes {
        watchers { totalCount }
        releases { totalCount }
        packages { totalCount }
        diskUsage
        licenseInfo { name spdxId }
      }
    }
  }
}
"""


class Stats(object):
    """
    获取并存储有关 GitHub 使用情况的统计数据。
    """

    def __init__(
        self,
        username: str,
        access_token: str,
        session: aiohttp.ClientSession,
        exclude_repos: Optional[Set] = None,
        exclude_langs: Optional[Set] = None,
        ignore_forked_repos: bool = False,
    ):
        self.username = username
        self._ignore_forked_repos = ignore_forked_repos
        self._exclude_repos = set() if exclude_repos is None else exclude_repos
        self._exclude_langs = set() if exclude_langs is None else exclude_langs
        self.queries = Queries(username, access_token, session)

        self._name: Optional[str] = None
        self._stargazers: Optional[int] = None
        self._forks: Optional[int] = None
        self._total_contributions: Optional[int] = None
        self._languages: Optional[Dict[str, Any]] = None
        self._repos: Optional[Set[str]] = None
        self._lines_changed: Optional[Tuple[int, int]] = None
        self._views: Optional[int] = None
        self._contribution_calendar: Optional[Dict] = None
        self._contribution_totals: Optional[Tuple[int, int, int]] = None
        self._panel: Optional[Dict] = None

    async def to_str(self) -> str:
        """
        :return: 所有现有统计数据的汇总
        """
        languages = await self.languages_proportional
        formatted_languages = "\n  - ".join(
            [f"{k}: {v:0.4f}%" for k, v in languages.items()]
        )
        lines_changed = await self.lines_changed
        return f"""Name: {await self.name}
Stargazers: {await self.stargazers:,}
Forks: {await self.forks:,}
All-time contributions: {await self.total_contributions:,}
Repositories with contributions: {len(await self.repos)}
Lines of code added: {lines_changed[0]:,}
Lines of code deleted: {lines_changed[1]:,}
Lines of code changed: {lines_changed[0] + lines_changed[1]:,}
Project page views: {await self.views:,}
Languages:
  - {formatted_languages}"""

    async def get_stats(self) -> None:
        """
        通过一次大型查询获取大量汇总统计数据。涵盖众多属性。
        """
        self._stargazers = 0
        self._forks = 0
        self._languages = dict()
        self._repos = set()

        exclude_langs_lower = {x.lower() for x in self._exclude_langs}

        next_owned = None
        next_contrib = None
        while True:
            raw_results = await self.queries.query(
                Queries.repos_overview(
                    owned_cursor=next_owned, contrib_cursor=next_contrib
                )
            )
            raw_results = raw_results if raw_results is not None else {}

            self._name = raw_results.get("data", {}).get("viewer", {}).get("name", None)
            if self._name is None:
                self._name = (
                    raw_results.get("data", {})
                    .get("viewer", {})
                    .get("login", "No Name")
                )

            contrib_repos = (
                raw_results.get("data", {})
                .get("viewer", {})
                .get("repositoriesContributedTo", {})
            )
            owned_repos = (
                raw_results.get("data", {}).get("viewer", {}).get("repositories", {})
            )

            repos = owned_repos.get("nodes", [])
            if not self._ignore_forked_repos:
                repos += contrib_repos.get("nodes", [])

            for repo in repos:
                if repo is None:
                    continue
                name = repo.get("nameWithOwner")
                if name in self._repos or name in self._exclude_repos:
                    continue
                self._repos.add(name)
                self._stargazers += repo.get("stargazers").get("totalCount", 0)
                self._forks += repo.get("forkCount", 0)

                # 遍历每个仓库的语言数据
                for lang in repo.get("languages", {}).get("edges", []):
                    name = lang.get("node", {}).get("name", "Other")
                    languages = await self.languages
                    # 跳过需排除的语言
                    if name.lower() in exclude_langs_lower:
                        continue
                    # 累加该语言的总字节数和出现次数（出现次数指在多少个仓库中使用）
                    if name in languages:
                        languages[name]["size"] += lang.get("size", 0)
                        languages[name]["occurrences"] += 1
                    else:
                        # 首次统计该语言，初始化数据
                        languages[name] = {
                            "size": lang.get("size", 0),
                            "occurrences": 1,
                            "color": lang.get("node", {}).get("color"),
                        }

            if owned_repos.get("pageInfo", {}).get(
                "hasNextPage", False
            ) or contrib_repos.get("pageInfo", {}).get("hasNextPage", False):
                next_owned = owned_repos.get("pageInfo", {}).get(
                    "endCursor", next_owned
                )
                next_contrib = contrib_repos.get("pageInfo", {}).get(
                    "endCursor", next_contrib
                )
            else:
                break

        # 计算所有语言的总字节数
        langs_total = sum([v.get("size", 0) for v in self._languages.values()])
        for k, v in self._languages.items():
            v["prop"] = 100 * (v.get("size", 0) / langs_total)

    @property
    async def name(self) -> str:
        """
        :return: GitHub 用户名 (e.g., Jacob Strieb)
        """
        if self._name is not None:
            return self._name
        await self.get_stats()
        assert self._name is not None
        return self._name

    @property
    async def stargazers(self) -> int:
        """
        :return: 用户所管理项目中的总 star 数量
        """
        if self._stargazers is not None:
            return self._stargazers
        await self.get_stats()
        assert self._stargazers is not None
        return self._stargazers

    @property
    async def forks(self) -> int:
        """
        :return: 用户所管理的项目中的总 fork 数
        """
        if self._forks is not None:
            return self._forks
        await self.get_stats()
        assert self._forks is not None
        return self._forks

    @property
    async def languages(self) -> Dict:
        """
        :return: 用户使用的编程语言统计
        """
        if self._languages is not None:
            return self._languages
        await self.get_stats()
        assert self._languages is not None
        return self._languages

    @property
    async def languages_proportional(self) -> Dict:
        """
        :return: 用户使用的编程语言统计（包括使用比例）
        """
        if self._languages is None:
            await self.get_stats()
            assert self._languages is not None

        return {k: v.get("prop", 0) for (k, v) in self._languages.items()}

    @property
    async def repos(self) -> Set[str]:
        """
        :return: 用户所创建的存储库的名称列表
        """
        if self._repos is not None:
            return self._repos
        await self.get_stats()
        assert self._repos is not None
        return self._repos

    @property
    async def total_contributions(self) -> int:
        """
        :return: 由 GitHub 定义的用户总贡献量的统计值
        """
        if self._total_contributions is not None:
            return self._total_contributions

        self._total_contributions = 0
        years = (
            (await self.queries.query(Queries.contrib_years()))
            .get("data", {})
            .get("viewer", {})
            .get("contributionsCollection", {})
            .get("contributionYears", [])
        )
        by_year = (
            (await self.queries.query(Queries.all_contribs(years)))
            .get("data", {})
            .get("viewer", {})
            .values()
        )
        for year in by_year:
            self._total_contributions += year.get("contributionCalendar", {}).get(
                "totalContributions", 0
            )
        return cast(int, self._total_contributions)

    @property
    async def contribution_calendar(self) -> Dict:
        """
        :return: 当前年份的贡献日历（含逐日贡献数、颜色与星期几）
        """
        if self._contribution_calendar is not None:
            return self._contribution_calendar

        year = datetime.now().year
        raw = await self.queries.query(Queries.contribs_calendar(str(year)))
        self._contribution_calendar = (
            raw.get("data", {})
            .get("viewer", {})
            .get("contributionsCollection", {})
            .get("contributionCalendar", {})
        )
        return self._contribution_calendar

    @staticmethod
    def _calendar_stats(cal: Dict):
        """从贡献日历逐日数据计算：最佳连续天数、单日最高、日均"""
        counts = []
        for week in cal.get("weeks", []) or []:
            for day in week.get("contributionDays", []) or []:
                counts.append(day.get("contributionCount", 0) or 0)
        if not counts:
            return 0, 0, "0.00"
        highest = max(counts)
        total = sum(counts)
        avg = f"{total / len(counts):.2f}"
        best = cur = 0
        for c in counts:
            if c > 0:
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
        return best, highest, avg

    @property
    async def contribution_totals(self) -> Tuple[int, int, int]:
        """
        :return: (总提交数, 总 PR 评审数, 总 issue 贡献数)，按年累加得到
        """
        if self._contribution_totals is not None:
            return self._contribution_totals

        years = (
            (await self.queries.query(Queries.contrib_years()))
            .get("data", {})
            .get("viewer", {})
            .get("contributionsCollection", {})
            .get("contributionYears", [])
        )
        by_year = (
            (await self.queries.query(Queries.all_contribs(years)))
            .get("data", {})
            .get("viewer", {})
            .values()
        )
        commits = pr_reviews = issues = 0
        for year in by_year:
            commits += year.get("totalCommitContributions", 0) or 0
            pr_reviews += year.get("totalPullRequestReviewContributions", 0) or 0
            issues += year.get("totalIssueContributions", 0) or 0
        self._contribution_totals = (commits, pr_reviews, issues)
        return self._contribution_totals

    @property
    async def panel(self) -> Dict:
        """
        :return: 信息面板所需的全部统计数据（名称/头像/社区/活动/仓库/提交）
        """
        if self._panel is not None:
            return self._panel

        raw = await self.queries.query(Queries.panel_viewer())
        viewer = raw.get("data", {}).get("viewer", {}) or {}

        name = viewer.get("name") or viewer.get("login", "")
        avatar = viewer.get("avatarUrl", "")

        joined = 0
        created = viewer.get("createdAt", "")
        if created:
            try:
                created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                joined = max(0, (datetime.now(created_dt.tzinfo) - created_dt).days // 365)
            except Exception:
                joined = 0

        def tc(obj):
            return (obj or {}).get("totalCount", 0) or 0

        commits, pr_reviewed, issues_comments = await self.contribution_totals

        raw2 = await self.queries.query(Queries.panel_repos())
        repos = (
            raw2.get("data", {}).get("viewer", {}).get("repositories", {}).get("nodes", [])
            or []
        )
        watchers = releases = packages = disk = 0
        license_counts = {}
        for repo in repos:
            if not isinstance(repo, dict):
                continue
            watchers += tc(repo.get("watchers"))
            releases += tc(repo.get("releases"))
            packages += tc(repo.get("packages"))
            disk += repo.get("diskUsage", 0) or 0
            lic = repo.get("licenseInfo") or {}
            lic_name = lic.get("spdxId") or lic.get("name")
            if lic_name:
                license_counts[lic_name] = license_counts.get(lic_name, 0) + 1
        license_ = max(license_counts, key=license_counts.get) if license_counts else "None"

        best_streak, highest_day, avg_day = self._calendar_stats(await self.contribution_calendar)

        self._panel = {
            "name": name,
            "avatar": avatar,
            "joined": joined,
            "followed": tc(viewer.get("followers")),
            "following": tc(viewer.get("following")),
            "starred": tc(viewer.get("starredRepositories")),
            "watching": tc(viewer.get("watching")),
            "sponsoring": tc(viewer.get("sponsorshipsAsSponsor")),
            "commits": commits,
            "pr_opened": tc(viewer.get("pullRequests")),
            "pr_reviewed": pr_reviewed,
            "issues_opened": tc(viewer.get("issues")),
            "issues_comments": issues_comments,
            "repos": len(await self.repos),
            "license": license_,
            "stargazers": await self.stargazers,
            "forkers": await self.forks,
            "watchers": watchers,
            "releases": releases,
            "packages": packages,
            "mb_used": f"{disk / 1024:.1f}",
            "sponsors": tc(viewer.get("sponsorshipsAsMaintainer")),
            "best_streak": best_streak,
            "highest_day": highest_day,
            "avg_day": avg_day,
        }
        return self._panel

    @property
    async def lines_changed(self) -> Tuple[int, int]:
        """
        :return: 用户所添加、删除或修改的总行数（包括新增、删除和修改的行数）
        """
        if self._lines_changed is not None:
            return self._lines_changed
        additions = 0
        deletions = 0
        for repo in await self.repos:
            r = await self.queries.query_rest(f"/repos/{repo}/stats/contributors")
            for author_obj in r:
                # Handle malformed response from the API by skipping this repo
                if not isinstance(author_obj, dict) or not isinstance(
                    author_obj.get("author", {}), dict
                ):
                    continue
                author = author_obj.get("author", {}).get("login", "")
                if author != self.username:
                    continue

                for week in author_obj.get("weeks", []):
                    additions += week.get("a", 0)
                    deletions += week.get("d", 0)

        self._lines_changed = (additions, deletions)
        return self._lines_changed

    @property
    async def views(self) -> int:
        """
        注意: 仅返回过去 14 天内的视图（依据 GitHub API 的规定）
        :return: 用户项目所获得的总页面浏览量
        """
        if self._views is not None:
            return self._views

        total = 0
        for repo in await self.repos:
            r = await self.queries.query_rest(f"/repos/{repo}/traffic/views")
            for view in r.get("views", []):
                total += view.get("count", 0)

        self._views = total
        return total


###############################################################################
# Main Function
###############################################################################


async def main() -> None:
    """
    主要用于测试；此模块通常不会单独运行
    """
    access_token = os.getenv("ACCESS_TOKEN")
    user = os.getenv("GITHUB_ACTOR")

    if access_token is None or user is None:
        raise RuntimeError(
            "ACCESS_TOKEN and GITHUB_ACTOR environment variables cannot be None!"
        )
    async with aiohttp.ClientSession() as session:
        s = Stats(user, access_token, session)
        print(await s.to_str())


if __name__ == "__main__":
    asyncio.run(main())